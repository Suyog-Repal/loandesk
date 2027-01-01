"""Processing, recovery, corrections, decisions and history, through the API and a real Postgres."""

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from api_support import Browser, browser, postgres, refused, server, sql  # noqa: F401  fixtures
from fakes import FakeLLM
from test_dataset import EXPECTED, PDFS

from app import api, processing
from app.config import settings
from app.extraction import StatementPage
from app.llm import Call, FallbackProvider, LLMError, LLMUnavailable
from app.notes import NoteAnswer
from app.tables import Run


def facts(view):
    return {f["key"]: f for f in view["facts"]}


def rules(view):
    return {r["rule_id"]: r["result"] for r in view["assessment"]["rules"]}


def actions(browser, app_id):
    return [e["action"] for e in browser.get(f"/api/applications/{app_id}/audit").json()]


@pytest.mark.parametrize("case_id", EXPECTED)
def test_every_case_through_the_api(browser, case_id):
    app_id, view = browser.assessed(case_id)
    want, got = EXPECTED[case_id], facts(view)
    assert view["application"]["status"] == "assessed" and view["run"]["status"] == "succeeded"
    assert rules(view) == want["rules"] and view["assessment"]["recommendation"] == want["outcome"]
    assert {k: view["assessment"]["calculations"][k] for k in want["calculations"]} == want["calculations"]
    for key in ("net_monthly_income", "existing_emis", "average_balance"):
        assert got[key]["value"] == want["facts"][key]
    for key in ("bounce_count", "employment_months"):
        assert got[key]["value"] == (None if want["facts"][key] is None else str(want["facts"][key]))
    assert view["assessment"]["draft_note"].startswith(f"Draft recommendation: {want['outcome'].title()}")
    ids = {d["id"] for d in view["documents"]}
    for fact in got.values():
        assert all(e["document"] in ids and e["quote"] for e in fact["evidence"]) and (fact["evidence"] or fact["value"] is None)


# Processing and recovery

def test_starting_twice_gives_one_run(browser, server):
    app_id = browser.filled()
    with ThreadPoolExecutor(4) as pool:
        runs = list(pool.map(lambda _: browser.process(app_id, run=False)["id"], range(4)))
    assert len(set(runs)) == 1 and sql("SELECT count(*) FROM processing_runs")[0][0] == 1
    assert browser.view(app_id)["application"]["status"] == "processing"


def test_nothing_changes_while_processing(browser):
    app_id = browser.filled()
    document = browser.view(app_id)["documents"][0]["id"]
    browser.process(app_id, run=False)
    refused(browser.patch(f"/api/applications/{app_id}", json={"tenure_months": 24}), 409, "processing")
    refused(browser.delete(f"/api/documents/{document}"), 409, "processing")
    refused(browser.correct(app_id, "bounce_count", "0"), 409, "processing")


def test_processing_needs_documents(browser):
    refused(browser.post(f"/api/applications/{browser.create()}/process"), 409, "no_documents")


def test_a_model_outage_fails_the_run_and_a_retry_keeps_finished_work(browser, server):
    """An outage must not turn into a Refer that looks like a finding about the applicant."""
    app_id = browser.filled()

    class Out(FakeLLM):
        def complete(self, system, content, schema):
            if schema is StatementPage:
                raise LLMUnavailable("The model's usage limit is reached.")
            return super().complete(system, content, schema)
    server.llm = Out()
    browser.process(app_id)
    view = browser.view(app_id)
    assert (view["application"]["status"], view["run"]["error_code"]) == ("failed", "model_unavailable")
    assert view["assessment"] is None and "usage limit" in view["run"]["error_message"]

    server.llm = FakeLLM()
    browser.process(app_id)
    assert browser.view(app_id)["assessment"]["recommendation"] == "APPROVE"
    assert [c[2] for c in server.llm.calls] == [StatementPage, NoteAnswer]  # the three slips were not read again
    assert sql("SELECT count(*) FROM model_answers")[0][0] == 0
    assert actions(browser, app_id)[-4:] == ["processing_started", "processing_failed", "processing_started", "processing_completed"]


class Standin(FakeLLM):
    """A provider with a name that answers the first few calls and is then not available."""

    def __init__(self, name, answers=99):
        super().__init__()
        self.name, self.model, self.answers = name, f"{name}-m", answers

    def complete(self, *args):
        self.last = None
        if len(self.calls) == self.answers:
            raise LLMUnavailable("The model's usage limit is reached.", "usage limit reached", 600)
        answer = super().complete(*args)
        self.last = Call(provider=self.name, model=self.model, seconds=1, prompt_tokens=10, completion_tokens=5)
        return answer


def test_a_switch_midway_keeps_finished_work_and_records_who_did_what(browser, server):
    groq, gemini = Standin("groq", 2), Standin("gemini")
    server.llm = FallbackProvider([groq, gemini], {})
    app_id, view = browser.assessed()
    a = view["assessment"]
    assert a["recommendation"] == "APPROVE" and (len(groq.calls), len(gemini.calls)) == (2, 3)
    assert (a["provider"], a["model"]) == ("groq and gemini", "groq-m and gemini-m")
    assert [(c["stage"], c["provider"], c["fallback_reason"]) for c in a["model_calls"]] == [
        ("salary_slip", "groq", None), ("salary_slip", "groq", None), ("salary_slip", "gemini", "usage limit reached"),
        ("bank_statement", "gemini", "usage limit reached"), ("note", "gemini", "usage limit reached")]
    assert a["model_calls"][0]["prompt_tokens"] == 10 and view["run"]["backup_model"] is None
    assert browser.get(f"/api/applications/{app_id}/audit").json()[-1]["details"]["fallback_reason"] == "usage limit reached"


def test_the_switch_shows_while_processing(browser, server):
    seen, app_id = [], browser.filled()

    class Watched(Standin):
        def complete(self, *args):
            seen.append(browser.view(app_id)["run"]["backup_model"])
            return super().complete(*args)
    server.llm = FallbackProvider([Watched("groq", 1), Watched("gemini")], {})
    browser.process(app_id)
    assert seen == [None, None, "gemini-m", "gemini-m", "gemini-m", "gemini-m"]  # before the switch, then each call after it


def test_when_both_providers_fail_the_next_try_continues(browser, server):
    server.llm = FallbackProvider([Standin("groq", 1), Standin("gemini", 2)], {})
    app_id, view = browser.assessed()
    message = view["run"]["error_message"]
    assert view["run"]["error_code"] == "model_unavailable" and view["assessment"] is None
    assert "Groq: usage limit reached, Gemini: usage limit reached" in message and "finished work is kept" in message
    server.llm = Standin("gemini")  # even another setup does not repeat what is finished
    browser.process(app_id)
    a = browser.view(app_id)["assessment"]
    assert len(server.llm.calls) == 2 and [c["provider"] for c in a["model_calls"]] == ["groq", "gemini", "gemini", "gemini", "gemini"]


def test_continuing_after_an_outage_is_free_only_for_the_shared_limit(browser, server, monkeypatch):
    monkeypatch.setattr(settings, "daily_runs", 1)
    monkeypatch.setattr(settings, "daily_runs_per_workspace", 3)
    server.llm = Standin("groq", 1)
    app_id, _ = browser.assessed()
    browser.process(app_id)
    server.llm = FakeLLM()
    browser.process(app_id)
    assert browser.view(app_id)["application"]["status"] == "assessed"
    refused(browser.post(f"/api/applications/{app_id}/process"), 429, "limit_reached")


def test_a_note_outage_still_gives_an_assessment(browser, server):
    server.llm = FakeLLM(fail=(NoteAnswer,))
    _, view = browser.assessed()
    assert view["assessment"]["recommendation"] == "APPROVE" and view["assessment"]["note_source"] == "template"


def test_a_missing_key_is_reported(browser, monkeypatch):
    def missing(_):
        raise LLMError("GROQ_API_KEY is not set.")
    monkeypatch.setattr(processing, "get_provider", missing)
    _, view = browser.assessed()
    assert view["run"]["error_code"] == "model_not_configured" and "KEY" not in view["run"]["error_message"]


class Killed(BaseException):
    """Like a stopped process: nothing gets to tidy up."""


def stop_after(calls):
    class Stops(FakeLLM):
        def complete(self, *args):
            if len(self.calls) == calls:
                raise Killed
            return super().complete(*args)
    return Stops()


@pytest.mark.parametrize("calls", range(5))
def test_a_killed_run_continues_where_it_stopped(browser, server, calls):
    app_id = browser.filled("A11")
    run_id = uuid.UUID(browser.process(app_id, run=False)["id"])
    server.llm = stop_after(calls)
    with pytest.raises(Killed):
        processing.process_run(run_id)
    server.submitted.clear()
    browser.view(app_id)
    assert server.submitted == []  # the lease is still held
    sql("UPDATE processing_runs SET lease_expires_at = now() - interval '1 second'")
    assert browser.view(app_id)["run"]["status"] == "running" and server.submitted == [run_id]  # asking picks it up
    server.llm = FakeLLM()
    processing.process_run(run_id)
    view = browser.view(app_id)
    assert view["assessment"]["recommendation"] == "REJECT" and view["run"]["attempt"] == 2
    assert len(server.llm.calls) == 5 - calls
    assert sql("SELECT (SELECT count(*) FROM facts), (SELECT count(*) FROM assessments)")[0] == (5, 1)


def test_startup_picks_up_unfinished_runs(browser, server):
    run_id = browser.process(browser.filled(), run=False)["id"]
    server.submitted.clear()
    processing.resume_unfinished()
    assert server.submitted == [uuid.UUID(run_id)]


def test_a_quick_restart_looks_again_until_the_old_lease_ends(browser, server):
    run_id = uuid.UUID(browser.process(browser.filled(), run=False)["id"])
    assert processing._claim(run_id)  # the old process held it, and was killed
    server.submitted.clear()
    waits = []

    class Stop:
        def wait(self, seconds):
            waits.append(seconds)
            if len(waits) == 1:
                assert server.submitted == []
                sql("UPDATE processing_runs SET lease_expires_at = now() - interval '1 second'")
            else:
                assert server.submitted == [run_id]
                processing.process_run(run_id)

    processing.recover(Stop())
    assert waits == [90, 90] and sql("SELECT status FROM processing_runs")[0][0] == "succeeded"


def test_shutting_down_hands_the_run_back_at_once(browser, server):
    app_id = browser.filled()
    run_id = uuid.UUID(browser.process(app_id, run=False)["id"])

    class ShutsDown(FakeLLM):
        def complete(self, *args):
            processing.release()
            return super().complete(*args)

    server.llm = ShutsDown()
    processing.process_run(run_id)  # the old worker notices that it no longer holds the run
    assert sql("SELECT status, attempt FROM processing_runs")[0] == ("queued", 1)
    server.llm = FakeLLM()
    processing.process_run(run_id)
    assert browser.view(app_id)["run"]["status"] == "succeeded"


def test_a_worker_that_lost_its_lease_cannot_save(browser, server):
    app_id = browser.filled()
    run_id = uuid.UUID(browser.process(app_id, run=False)["id"])

    class Slow(FakeLLM):
        def complete(self, system, content, schema):
            if schema is NoteAnswer and server.llm is self:
                sql("UPDATE processing_runs SET lease_expires_at = now() - interval '1 second'")
                server.llm = FakeLLM()
                processing.process_run(run_id)  # a second worker takes over and finishes
            return super().complete(system, content, schema)
    server.llm = Slow()
    processing.process_run(run_id)
    assert browser.view(app_id)["run"]["attempt"] == 2
    assert sql("SELECT count(*) FROM assessments")[0][0] == 1 and actions(browser, app_id).count("processing_completed") == 1


def test_an_unexpected_error_is_tried_three_times(browser, server, caplog):
    class Broken(FakeLLM):
        def complete(self, *args):
            self.calls.append(args)
            raise RuntimeError("Ananya Deshmukh earns 80,000")
    server.llm = Broken()
    app_id, view = browser.assessed()
    assert (view["run"]["status"], view["run"]["attempt"], view["run"]["error_code"]) == ("failed", 3, "interrupted")
    assert len(server.llm.calls) == 3 and "RuntimeError" in caplog.text and "Ananya" not in caplog.text
    server.llm = FakeLLM()
    browser.process(app_id)
    assert browser.view(app_id)["application"]["status"] == "assessed"


def test_deleting_during_processing_is_harmless(browser, server):
    app_id = browser.filled()
    run_id = uuid.UUID(browser.process(app_id, run=False)["id"])

    class Deletes(FakeLLM):
        def complete(self, *args):
            browser.delete(f"/api/applications/{app_id}")
            return super().complete(*args)
    server.llm = Deletes()
    processing.process_run(run_id)
    assert sql("SELECT (SELECT count(*) FROM assessments), (SELECT count(*) FROM model_answers)")[0] == (0, 0)


def test_a_view_is_consistent_while_a_run_finishes(browser, server, monkeypatch):
    """The run is made to finish between two queries of one view."""
    app_id = browser.filled()
    run_id = uuid.UUID(browser.process(app_id, run=False)["id"])
    worker, original = threading.Thread(target=processing.process_run, args=(run_id,)), api.latest

    def latest(db, table, *rest):
        found = original(db, table, *rest)
        if table is Run and worker.ident is None:
            worker.start()
            worker.join(3)
        return found
    monkeypatch.setattr(api, "latest", latest)
    during = browser.view(app_id)
    worker.join()
    assert (during["application"]["status"], during["assessment"]) == ("processing", None)
    after = browser.view(app_id)
    assert after["application"]["status"] == "assessed" and after["assessment"]["is_current"]


def test_the_background_worker_finishes_a_run(browser, server, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(processing, "get_provider", lambda _: FakeLLM())
    app_id = browser.filled()
    browser.process(app_id, run=False)
    for _ in range(100):
        if browser.view(app_id)["application"]["status"] != "processing":
            break
        time.sleep(0.1)
    assert browser.view(app_id)["assessment"]["recommendation"] == "APPROVE"


@pytest.mark.parametrize("limit", ["daily_runs", "daily_runs_per_ip", "daily_runs_per_workspace"])
def test_processing_is_limited_each_day(browser, monkeypatch, limit):
    monkeypatch.setattr(settings, limit, 1)
    app_id, _ = browser.assessed()
    refused(browser.post(f"/api/applications/{app_id}/process"), 429, "limit_reached")
    assert browser.view(app_id)["application"]["status"] == "assessed"
    sql("UPDATE usage_counters SET day = day - 1")
    browser.process(app_id)


# Corrections

def test_a_correction_adds_an_assessment_and_keeps_what_was_read(browser, server):
    app_id, before = browser.assessed("A10")
    calls = len(server.llm.calls)
    after = browser.correct(app_id, "bounce_count", "1", "The second return was a bank error").json()
    fact = facts(after)["bounce_count"]
    assert (fact["value"], fact["extracted_value"], fact["status"]) == ("1", "2", "officer_confirmed")
    assert fact["correction"]["reason"] == "The second return was a bank error" and fact["evidence"]
    assert rules(before)["R4"] == "REFER" and rules(after)["R4"] == "PASS" and rules(after)["R8"] == "REFER"
    assert after["assessment"]["id"] != before["assessment"]["id"] and sql("SELECT count(*) FROM assessments")[0][0] == 2
    assert len(server.llm.calls) == calls  # no model is involved
    event = browser.get(f"/api/applications/{app_id}/audit").json()[-1]
    assert event["action"] == "fact_corrected" and event["details"] | {"original": "2", "value": "1"} == event["details"]


def test_a_missing_fact_can_be_supplied_but_not_confirmed(browser):
    app_id, view = browser.assessed("A09")
    assert facts(view)["net_monthly_income"]["value"] is None
    refused(browser.correct(app_id, "net_monthly_income"), 422, "value_required")
    after = browser.correct(app_id, "net_monthly_income", "65000.00").json()
    assert rules(after)["R2"] == "PASS" and rules(after)["R4"] == "NOT_EVALUATED" and after["assessment"]["recommendation"] == "REFER"


def test_confirming_keeps_the_exact_figure(browser):
    app_id, view = browser.assessed("A03")
    for value in (None, facts(view)["average_balance"]["value"]):
        after = browser.correct(app_id, "average_balance", value).json()
        assert facts(after)["average_balance"]["status"] == "officer_confirmed"
        assert after["assessment"]["calculations"] == view["assessment"]["calculations"] and rules(after) == rules(view)
    assert actions(browser, app_id)[-1] == "fact_confirmed"


def explanation(view, rule_id):
    return next(r["explanation"] for r in view["assessment"]["rules"] if r["rule_id"] == rule_id)


def test_a_settled_dispute_can_reject(browser):
    """A06: slip and bank disagree. Once the officer settles on a low income, R2 may reject."""
    app_id, view = browser.assessed("A06")
    assert [d["settled"] for d in facts(view)["net_monthly_income"]["differences"]] and rules(view)["R8"] == "REFER"
    after = browser.correct(app_id, "net_monthly_income", "20000").json()
    assert rules(after)["R2"] == "REJECT" and rules(after)["R8"] == "PASS"
    assert all(d["settled"] for d in facts(after)["net_monthly_income"]["differences"])
    assert "Settled by the officer: Salary slip and bank credit differ" in explanation(after, "R8")


def test_a_correction_settles_only_its_own_difference(browser):
    """A06 with an EMI nobody saw: two figures in dispute. Each correction closes one."""
    app_id, view = browser.assessed("A06", declared_emis=["4321.00"])
    salary, emi = (facts(view)[k]["differences"][0]["message"] for k in ("net_monthly_income", "existing_emis"))
    untouched = browser.correct(app_id, "average_balance").json()
    assert explanation(untouched, "R8") == explanation(view, "R8")

    first = browser.correct(app_id, "existing_emis", "0").json()
    open_part, settled_part = explanation(first, "R8").split(" Settled by the officer: ")
    assert rules(first)["R8"] == "REFER" and salary in open_part and emi not in open_part and emi in settled_part
    assert [d["settled"] for d in facts(first)["net_monthly_income"]["differences"]] == [False] * len(facts(view)["net_monthly_income"]["differences"])

    second = browser.correct(app_id, "net_monthly_income", "60000").json()
    assert rules(second)["R8"] == "PASS"


def test_no_correction_settles_a_difference_about_identity_or_instructions(browser):
    app_id, view = browser.assessed("A10", name="Someone Else")
    for key in facts(view):
        after = browser.correct(app_id, key, facts(view)[key]["value"] or "1").json()
    assert rules(after)["R8"] == "REFER"
    assert "name differs" in explanation(after, "R8") and "instruct the reader" in explanation(after, "R8")


def test_an_old_correction_does_not_settle_a_difference_found_later(browser):
    """The figure read is the same, but the officer never saw that the EMI list disagrees."""
    app_id, view = browser.assessed("A01")
    read = facts(view)["existing_emis"]["value"]
    assert facts(view)["existing_emis"]["differences"] == []
    browser.correct(app_id, "existing_emis")
    browser.patch(f"/api/applications/{app_id}", json={"declared_emis": []})
    browser.process(app_id)
    later = browser.view(app_id)
    fact = facts(later)["existing_emis"]
    assert fact["extracted_value"] == read and fact["needs_confirmation"] and fact["status"] == "verified"
    assert [d["settled"] for d in fact["differences"]] == [False] and rules(later)["R8"] == "REFER"
    settled = browser.correct(app_id, "existing_emis").json()
    assert rules(settled)["R8"] == "PASS"
    browser.process(app_id)  # the same difference again, which the officer has seen
    assert rules(browser.view(app_id))["R8"] == "PASS"


@pytest.mark.parametrize("key, value", [
    ("bounce_count", "1.5"), ("bounce_count", "-1"), ("existing_emis", "-1"), ("net_monthly_income", "0"), ("net_monthly_income", 50000.5),
    ("net_monthly_income", "1e30"), ("bounce_count", "99999999999"), ("age", "30"),
])
def test_impossible_corrections_are_refused(browser, key, value):
    app_id, _ = browser.assessed()
    refused(browser.correct(app_id, key, value), 422, "invalid_request")
    refused(browser.correct(app_id, "bounce_count", "0", reason=" "), 422, "invalid_request")
    assert sql("SELECT count(*) FROM fact_corrections")[0][0] == 0


def test_a_correction_survives_a_new_run_unless_the_reading_changed(browser, server):
    app_id, _ = browser.assessed("A10")
    browser.correct(app_id, "bounce_count", "1")
    browser.process(app_id)
    same = browser.view(app_id)
    assert facts(same)["bounce_count"]["value"] == "1" and rules(same)["R4"] == "PASS"

    def lose_rows(schema, answer):
        if schema is StatementPage:
            del answer["transactions"][:2]
    server.llm = FakeLLM(lose_rows)
    browser.process(app_id)
    changed = facts(browser.view(app_id))["bounce_count"]
    assert changed["value"] is None and changed["needs_confirmation"] is True and changed["correction"]["corrected_value"] == "1"


# Changes, notes and decisions

def test_changed_inputs_need_processing_again(browser):
    app_id, view = browser.assessed()
    browser.patch(f"/api/applications/{app_id}", json={"requested_amount": "600000"})
    after = browser.view(app_id)
    assert after["application"]["status"] == "draft" and after["assessment"]["is_current"] is False
    refused(browser.decide(app_id, view["assessment"]["id"], "APPROVE"), 409, "not_assessed")
    refused(browser.correct(app_id, "bounce_count"), 409, "not_assessed")
    browser.process(app_id)
    document = browser.view(app_id)["documents"][0]["id"]
    browser.delete(f"/api/documents/{document}")
    assert browser.view(app_id)["application"]["status"] == "draft"


def test_an_unchanged_update_keeps_the_assessment(browser):
    app_id, _ = browser.assessed()
    browser.patch(f"/api/applications/{app_id}", json={"name": "Ananya Deshmukh", "declared_emis": ["8000"]})
    assert browser.view(app_id)["application"]["status"] == "assessed"


def test_a_decision_is_final(browser):
    app_id, view = browser.assessed()
    made = browser.decide(app_id, view["assessment"]["id"], "APPROVE")
    assert made.status_code == 201 and made.json()["final_note"] == view["assessment"]["draft_note"]
    refused(browser.decide(app_id, view["assessment"]["id"], "REJECT", override_reason="Changed my mind"), 409, "already_decided")
    refused(browser.correct(app_id, "bounce_count", "3"), 409, "already_decided")
    refused(browser.patch(f"/api/applications/{app_id}", json={"tenure_months": 24}), 409, "already_decided")
    refused(browser.delete(f"/api/documents/{view['documents'][0]['id']}"), 409, "already_decided")
    refused(browser.upload(app_id, PDFS / "A02/salary-slip-2026-10.pdf"), 409, "already_decided")
    refused(browser.post(f"/api/applications/{app_id}/process"), 409, "already_decided")
    item = browser.get("/api/applications").json()["items"][0]
    assert (item["status"], item["recommendation"], item["outcome"]) == ("decided", "APPROVE", "APPROVE")


def test_a_different_decision_needs_a_reason(browser):
    app_id, view = browser.assessed("A04")
    refused(browser.decide(app_id, view["assessment"]["id"], "APPROVE"), 422, "override_reason_required")
    made = browser.decide(app_id, view["assessment"]["id"], "APPROVE", override_reason="Income is one rupee short").json()
    assert (made["outcome"], made["override_reason"]) == ("APPROVE", "Income is one rupee short")
    last = browser.get(f"/api/applications/{app_id}/audit").json()[-1]
    assert last["details"]["recommendation"] == "REJECT" and last["details"]["override_reason"] == "Income is one rupee short"


def test_an_outdated_assessment_cannot_be_decided(browser):
    app_id, old = browser.assessed("A10")
    browser.correct(app_id, "bounce_count", "3")
    refused(browser.decide(app_id, old["assessment"]["id"], "REFER"), 409, "newer_assessment")


def test_a_result_under_an_older_policy_cannot_be_decided(browser, monkeypatch):
    app_id, view = browser.assessed()
    newer = api.load_policy().model_copy(update={"version": "demo-1.1"})
    monkeypatch.setattr(api, "load_policy", lambda: newer)
    assert browser.view(app_id)["assessment"]["is_current"] is False
    assert browser.get("/api/applications").json()["items"][0]["recommendation"] is None
    refused(browser.decide(app_id, view["assessment"]["id"], "APPROVE"), 409, "policy_changed")
    refused(browser.put(f"/api/applications/{app_id}/note", json={"assessment_id": view["assessment"]["id"], "text": "x"}), 409, "policy_changed")
    monkeypatch.undo()
    assert sql("SELECT count(*) FROM decisions")[0][0] == 0


def test_a_decision_keeps_its_result_when_the_policy_changes_later(browser, monkeypatch):
    app_id, view = browser.assessed()
    browser.decide(app_id, view["assessment"]["id"], "APPROVE")
    newer = api.load_policy().model_copy(update={"version": "demo-1.1"})
    monkeypatch.setattr(api, "load_policy", lambda: newer)
    assert browser.view(app_id)["assessment"]["is_current"] is True


def test_two_decisions_at_once_record_one(browser):
    app_id, view = browser.assessed()
    with ThreadPoolExecutor(4) as pool:
        codes = list(pool.map(lambda _: browser.decide(app_id, view["assessment"]["id"], "APPROVE").status_code, range(4)))
    assert sorted(codes) == [201, 409, 409, 409] and sql("SELECT count(*) FROM decisions")[0][0] == 1


def test_the_officers_note_becomes_final_only_for_the_assessment_it_was_written_for(browser):
    app_id, view = browser.assessed("A10")
    url = f"/api/applications/{app_id}/note"
    assert browser.put(url, json={"assessment_id": view["assessment"]["id"], "text": "My note"}).json()["is_current"] is True
    newer = browser.correct(app_id, "bounce_count", "1").json()
    assert newer["officer_note"] == {"text": "My note", "is_current": False}
    refused(browser.put(url, json={"assessment_id": view["assessment"]["id"], "text": "Late"}), 409, "newer_assessment")
    browser.put(url, json={"assessment_id": newer["assessment"]["id"], "text": "My new note"})
    assert browser.decide(app_id, newer["assessment"]["id"], "REFER").json()["final_note"] == "My new note"


def test_the_history_tells_the_whole_story(browser):
    app_id, view = browser.assessed()
    browser.correct(app_id, "bounce_count")
    browser.decide(app_id, browser.view(app_id)["assessment"]["id"], "APPROVE")
    events = browser.get(f"/api/applications/{app_id}/audit").json()
    assert [e["action"] for e in events] == [
        "application_created", *["document_added"] * 4, "processing_started", "processing_completed", "fact_confirmed", "decision_recorded"]
    assert [e["actor"] for e in events if e["actor"] == "system"] == ["system"] and "Ananya" not in str(events)
