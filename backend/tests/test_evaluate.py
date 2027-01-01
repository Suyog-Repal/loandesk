"""The scorer gives full marks to a perfect reader and notices each kind of mistake."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from fakes import FakeLLM
from test_dataset import APPLICANTS, EXPECTED, PDFS

import evaluate
from app.extraction import SlipPage, StatementPage
from app.llm import LLMUnavailable


class Timed(FakeLLM):
    used = []

    def complete(self, *args):
        self.used.append({"requests": [], "minute_limit_wait": 0, "at": "2027-01-01"})
        return super().complete(*args)


def score(policy, case_id, edit=None):
    return evaluate.run_case(PDFS / case_id, APPLICANTS[case_id], EXPECTED[case_id], "2027-01-04", Timed(edit), policy)


def test_a_perfect_reader_gets_full_marks(policy):
    got = evaluate.total([score(policy, c) for c in EXPECTED])
    assert got["recommendations"] == [11, 11] and got["rules"] == [99, 99] and got["facts"] == [55, 55] and got["calculations"] == [33, 33]
    assert got["fields_right_wrong_left_out"] == {"header": [264, 0, 0], "transactions": [192, 0, 0]}
    e = got["evidence"]
    assert e["shown"] == e["on_page"] == e["right_quote"] and e["expected"] == e["supplied"] > 250
    assert got["wrong_approvals"] == got["facts_wrong_but_shown_as_verified"] == got["notes_from_template"] == 0


def test_mistakes_are_counted(policy):
    def edit(schema, answer):
        if schema is StatementPage:
            answer["transactions"].pop(3)
            answer["account_name"] = None
        elif schema is SlipPage:
            answer["employer"]["value"] = answer["employer"]["quote"] = "Demo Business Park, Mumbai"
    case = score(policy, "A07", edit)
    assert case["fields"]["counts"] == {"header": [20, 3, 1], "transactions": [17, 0, 1]}
    assert evaluate.total([case])["facts"][0] < 5 and case["evidence"]["supplied"] < case["evidence"]["expected"]


def test_a_run_stops_at_the_limit_and_keeps_its_answers(monkeypatch):
    with TemporaryDirectory() as folder:
        stop_and_continue(Path(folder) / "saved.jsonl", monkeypatch)


def stop_and_continue(saved, monkeypatch):
    llm = evaluate.Recorder("key", "openai/gpt-oss-120b", saved, wait=False)
    fake = FakeLLM()
    monkeypatch.setattr(llm._llm, "complete", fake.complete)
    page = "PAGE 1\nSalary slip for May 2026\nPAGE 1"
    first = llm.complete("s", page, SlipPage)
    again = evaluate.Recorder("key", "openai/gpt-oss-120b", saved, wait=False)
    assert again.complete("s", page.replace("PAGE 1", "PAGE 2"), SlipPage) == first and len(fake.calls) == 1

    def refuse(*_):
        raise LLMUnavailable("The model's usage limit is reached.")
    monkeypatch.setattr(again._llm, "complete", refuse)
    with pytest.raises(evaluate.LimitReached):
        again.complete("another prompt", page, SlipPage)
    assert len([json.loads(x) for x in saved.read_text().splitlines()]) == 1
