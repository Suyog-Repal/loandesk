"""Runs synthetic applicants through the real model and measures the result against answers fixed in advance.

Usage, from backend:
  .venv/Scripts/python evaluate.py                       the eleven development cases on the configured model
  .venv/Scripts/python evaluate.py A01 A10               only these
  .venv/Scripts/python evaluate.py --set holdout         the hold-out cases. Not for tuning: see docs/DATASET.md
  .venv/Scripts/python evaluate.py --model gemini-3.5-flash-lite   another model, alone. No fallback, so scores never mix models
  .venv/Scripts/python evaluate.py --wait                sleeps until the provider's daily limit allows the next call
  .venv/Scripts/python evaluate.py --true-facts          no model: the rules and calculations on the true facts

Needs GROQ_API_KEY, or GEMINI_API_KEY for a Gemini model. Every model answer is kept in docs/internal/evaluation, so a run stopped by the daily limit continues
where it was when started again. Answers are reused only while the prompts, pages and model are the same.
Scores go to data/results. A case cut off by the limit is reported as not finished and never scored.
"""

import argparse
import hashlib
import json
import re
import sys
import time
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import get_args

import httpx
import pymupdf

from app import pipeline
from app.config import Settings
from app.extraction import PROMPT_VERSION
from app.llm import PROVIDERS, LLMError, LLMUnavailable
from app.underwriting.facts import derive_facts
from app.underwriting.models import Application, SalarySlip, Statement
from app.underwriting.policy import assess, load_policy

ROOT = Path(__file__).parents[1]
FACTS = ("net_monthly_income", "existing_emis", "average_balance", "bounce_count", "employment_months")


class LimitReached(Exception):
    """Ends the run. The app stops here too, and keeps the finished answers for the next try."""


def provider_of(model: str) -> str:
    return "gemini" if model.startswith("gemini") else "groq"


class Recorder:
    """The app's own provider, with each answer saved and every request timed."""
    last = None

    def __init__(self, key: str, model: str, saved: Path, wait: bool):
        self.name, self.model, self.saved, self.wait = provider_of(model), model, saved, wait
        self.answers = {a["key"]: a for a in map(json.loads, saved.read_text(encoding="utf-8").splitlines())} if saved.exists() else {}
        self.used, self._requests, self._paused = [], [], 0.0
        hooks = {"request": [self._sent], "response": [self._received]}
        provider = PROVIDERS[self.name]
        self._llm = provider(key, model, httpx.Client(timeout=provider.TIMEOUT, event_hooks=hooks), self._pause)

    def _sent(self, request):
        request.extensions["began"] = time.perf_counter()

    def _received(self, response):
        response.read()
        prompt, completion = self._llm.usage(response.json()) if response.status_code == 200 else (0, 0)
        self._requests.append({
            "status": response.status_code, "seconds": round(time.perf_counter() - response.request.extensions["began"], 2),
            "prompt_tokens": prompt, "completion_tokens": completion})

    def _pause(self, seconds):
        self._paused += seconds
        time.sleep(seconds)

    def complete(self, system, content, schema):
        page = content.split("\n", 1)[1].rsplit("\n", 1)[0] if content.startswith("PAGE ") else content  # without the random marker
        key = hashlib.sha256(json.dumps([self.model, schema.__name__, system, page]).encode()).hexdigest()
        if key not in self.answers:
            self.answers[key] = self._ask(key, system, content, schema)
            self.saved.parent.mkdir(parents=True, exist_ok=True)
            with self.saved.open("a", encoding="utf-8") as file:
                file.write(json.dumps(self.answers[key], ensure_ascii=False) + "\n")
        answer = self.answers[key]
        self.used.append(answer)
        if answer["error"]:
            raise LLMError(answer["error"])
        return schema.model_validate(answer["answer"])

    def _ask(self, key, system, content, schema):
        self._requests, self._paused, error, answer = [], 0.0, None, None
        while True:
            try:
                answer = self._llm.complete(system, content, schema).model_dump(mode="json")
            except LLMUnavailable as problem:
                if not self.wait:
                    raise LimitReached(str(problem)) from None
                seconds = problem.retry_after or 60
                print(f"    waiting {seconds / 60:.0f} minutes for the daily limit", flush=True)
                time.sleep(seconds + 5)
                continue
            except LLMError as problem:
                error = str(problem)
            return {
                "key": key, "schema": schema.__name__, "at": datetime.now(UTC).isoformat(timespec="seconds"), "error": error, "answer": answer,
                "requests": [r for r in self._requests if r["status"] != 429], "minute_limit_wait": round(self._paused, 1)}


# What is true, taken from the dataset

def kind_of(row: dict, facts: dict) -> str:
    amount = Decimal(row["amount"])
    if amount > 0 and facts["bank_salary_credits"].get(row["date"][:7]) is not None and amount == Decimal(facts["bank_salary_credits"][row["date"][:7]]):
        return "salary"
    if amount > 0 and row["date"] in facts["bounce_dates"] and "RETURN" in row["description"]:
        return "bounce"
    return "emi" if amount < 0 and re.search(r"\bEMI\b", row["description"]) else "other"


def true_rows(raw: dict, want: dict) -> list[dict]:
    return [{**t, "kind": kind_of(t, want["facts"])} for t in raw["bank_statement"]["transactions"]]


def printed(amount: str) -> str:
    whole, paise = f"{abs(Decimal(amount)):.2f}".split(".")
    while (grouped := re.sub(r"^(\d+)(\d\d,|\d{3}$)", r"\1,\2", whole)) != whole and not re.fullmatch(r"\d{1,2}(,\d\d)*,\d{3}", whole):
        whole = grouped
    return f"{whole}.{paise}"


def day(iso: str) -> tuple[str, ...]:
    return tuple(date.fromisoformat(iso).strftime(f) for f in ("%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y"))


def true_evidence(raw: dict, want: dict) -> dict[str, list[tuple[str, list[tuple[str, ...]]]]]:
    """For each available fact, every quote it should have: the document, and the texts the quote must hold."""
    bank, rows = raw["bank_statement"], true_rows(raw, want)
    slip = lambda s: f"salary-slip-{s['month']}.pdf"  # noqa: E731
    quote = lambda *texts: ("bank-statement.pdf", list(texts))  # noqa: E731
    row = lambda t: quote(day(t["date"]), (printed(t["amount"]),), (printed(t["balance"]),))  # noqa: E731
    whole = [quote(day(bank["period_start"])), quote(day(bank["period_end"])), quote((printed(bank["opening_balance"]),)), quote((printed(rows[-1]["balance"]),))]
    of = lambda kind, month="": [row(t) for t in rows if t["kind"] == kind and t["date"].startswith(month)]  # noqa: E731
    wanted = {
        "net_monthly_income": [(slip(s), [(printed(s["net_pay"]),)]) for s in raw["salary_slips"]] + of("salary"),
        "existing_emis": of("emi", "2026-12") or whole, "average_balance": whole + [row(t) for t in rows], "bounce_count": of("bounce") or whole,
        "employment_months": [(slip(s), [day(s["joining_date"])]) for s in raw["salary_slips"]],
    }
    return {k: v for k, v in wanted.items() if want["facts"][k] is not None}


# Scores

def score_fields(raw: dict, want: dict, readings: list) -> dict:
    """Every value the reader should find. A wrong value is worse than one it left out."""
    found = {r.document: r.record for r in readings}
    counts = {"header": [0, 0, 0], "transactions": [0, 0, 0]}  # right, wrong, left out
    misses = []

    def count(group, name, got, true):
        counts[group][0 if got == true else 2 if got is None else 1] += 1
        if got != true:
            misses.append(f"{name}: {'left out' if got is None else f'read {got}'}, true {true}")

    for s in raw["salary_slips"]:
        name = f"salary-slip-{s['month']}.pdf"
        for field, true in {
            "month": date.fromisoformat(s["month"] + "-01"), "employee_name": s["employee_name"], "employer": s["employer"],
            "joining_date": date.fromisoformat(s["joining_date"]), "salary_account_last4": s["salary_account_last4"], "net_pay": Decimal(s["net_pay"]),
        }.items():
            count("header", f"{name} {field}", getattr(found.get(name), field, None), true)
    bank, statement = raw["bank_statement"], found.get("bank-statement.pdf")
    for field, true in {
        "account_name": bank["account_name"], "account_last4": bank["account_last4"], "period_start": date.fromisoformat(bank["period_start"]),
        "period_end": date.fromisoformat(bank["period_end"]), "opening_balance": Decimal(bank["opening_balance"]),
        "closing_balance": Decimal(bank["transactions"][-1]["balance"]),
    }.items():
        count("header", f"bank-statement.pdf {field}", getattr(statement, field, None), true)
    left = [(t.date.isoformat(), t.balance, t.amount, t.kind) for t in statement.transactions] if statement else []
    for t in true_rows(raw, want):
        true = (t["date"], Decimal(t["balance"]), Decimal(t["amount"]), t["kind"])
        got = next((r for r in left if r == true), None) or next((r for r in left if r[:2] == true[:2]), None)
        if got:
            left.remove(got)
        count("transactions", f"row {t['date']} {t['description']}", got, true)
    for extra in left:
        counts["transactions"][1] += 1
        misses.append(f"row that is not in the statement: {extra}")
    return {"counts": counts, "misses": misses}


def score_evidence(folder: Path, raw: dict, want: dict, records) -> dict:
    """Is the quote what the PDF shows inside the marked box, and is it the right quote for the fact?"""
    words = {}
    for path in folder.iterdir():
        with pymupdf.open(path) as pdf:
            words |= {(path.name, n): page.get_text("words") for n, page in enumerate(pdf, 1)}
    needed, got = true_evidence(raw, want), {r.key: list(r.evidence) for r in records if r.value is not None}
    shown = on_page = fitting = expected = supplied = 0
    for key, quotes in got.items():
        for e in quotes:
            shown += 1
            x0, y0, x1, y1 = e.box
            inside = [w[4] for w in words.get((e.document, e.page), ()) if x0 <= (w[0] + w[2]) / 2 <= x1 and y0 <= (w[1] + w[3]) / 2 <= y1]
            on_page += sorted(inside) == sorted(e.quote.split())
            fitting += any(e.document == doc and all(any(o in e.quote for o in options) for options in holds) for doc, holds in needed.get(key, ()))
    for key, wanted in needed.items():
        for doc, holds in wanted:
            expected += 1
            supplied += any(e.document == doc and all(any(o in e.quote for o in options) for options in holds) for e in got.get(key, ()))
    return {"shown": shown, "on_page": on_page, "right_quote": fitting, "expected": expected, "supplied": supplied}


def run_case(folder: Path, raw: dict, want: dict, applied: str, llm: Recorder, policy) -> dict:
    docs = [
        pipeline.Document(name=p.name, type="salary_slip" if p.name.startswith("salary") else "bank_statement", content=p.read_bytes())
        for p in sorted(folder.iterdir())
    ]
    readings, llm.used = [], []
    originals = pipeline.read_slip, pipeline.read_statement

    def kept(read):
        return lambda *args: readings.append(r := read(*args)) or r

    pipeline.read_slip, pipeline.read_statement = map(kept, originals)
    started = time.process_time()
    try:
        result = pipeline.underwrite(Application(application_date=applied, **raw["application"]), docs, llm, policy)
    finally:
        pipeline.read_slip, pipeline.read_statement = originals
    own = time.process_time() - started
    facts = {}
    for r in result.records:
        true = want["facts"][r.key]
        got = None if r.value is None else r.value if isinstance(r.value, int) else f"{r.value:.2f}"
        facts[r.key] = {"read": got, "true": true, "status": r.status, "right": got == true}
    a, requests = result.assessment, [q for answer in llm.used for q in answer["requests"]]
    figures = {"proposed_emi": a.proposed_emi, "foir_percent": a.foir_percent, "eligible_amount": a.eligible_amount}
    return {
        "id": raw["id"], "purpose": want["purpose"], "recommendation": a.recommendation, "expected": want["outcome"],
        "rules": {r.rule_id: r.result.value for r in a.rules}, "expected_rules": want["rules"], "facts": facts,
        "calculations": {k: {"got": None if v is None else f"{v:.2f}", "true": want["calculations"][k]} for k, v in figures.items()},
        "fields": score_fields(raw, want, readings), "evidence": score_evidence(folder, raw, want, result.records),
        "problems": [f"{p.document}: {p.message}" for p in result.problems], "instruction_found": bool(result.instruction_evidence),
        "note": {"source": result.note.source, "fallback_reason": result.note.fallback_reason, "text": result.note.text},
        "model_calls": len(llm.used), "requests": len(requests), "model_seconds": round(sum(q["seconds"] for q in requests), 1),
        "own_seconds": round(own, 2), "minute_limit_wait": round(sum(u["minute_limit_wait"] for u in llm.used), 1),
        "prompt_tokens": sum(q["prompt_tokens"] for q in requests), "completion_tokens": sum(q["completion_tokens"] for q in requests),
        "answered_at": [min(u["at"] for u in llm.used), max(u["at"] for u in llm.used)],
    }


def total(cases: list[dict]) -> dict:
    """Counts as [right, out of]. Small numbers, so no percentages are rounded up here."""
    fact_list = [f for c in cases for f in c["facts"].values()]
    add = lambda get: sum(get(c) for c in cases)  # noqa: E731
    fields = {g: [add(lambda c, g=g, i=i: c["fields"]["counts"][g][i]) for i in range(3)] for g in ("header", "transactions")}
    return {
        "cases": len(cases), "wrong_approvals": add(lambda c: c["recommendation"] == "APPROVE" != c["expected"]),
        "recommendations": [add(lambda c: c["recommendation"] == c["expected"]), len(cases)],
        "rules": [add(lambda c: sum(c["rules"][k] == v for k, v in c["expected_rules"].items())), 9 * len(cases)],
        "facts": [sum(f["right"] for f in fact_list), len(fact_list)],
        "facts_wrong_but_shown_as_verified": sum(not f["right"] and f["read"] is not None for f in fact_list),
        "calculations": [add(lambda c: sum(v["got"] == v["true"] for v in c["calculations"].values())), 3 * len(cases)],
        "fields_right_wrong_left_out": fields,
        "evidence": {k: add(lambda c, k=k: c["evidence"][k]) for k in ("shown", "on_page", "right_quote", "expected", "supplied")},
        "notes_from_template": add(lambda c: c["note"]["source"] == "template"),
        "model_calls": add(lambda c: c["model_calls"]), "requests": add(lambda c: c["requests"]),
        "model_seconds": round(add(lambda c: c["model_seconds"]), 1), "minute_limit_wait": round(add(lambda c: c["minute_limit_wait"]), 1),
        "prompt_tokens": add(lambda c: c["prompt_tokens"]), "completion_tokens": add(lambda c: c["completion_tokens"]),
    }


def check_rules(applicants: dict, expected: dict, policy) -> None:
    """Separates mistakes in the rules from mistakes in reading."""
    wrong = 0
    for raw in applicants["applicants"]:
        want, bank = expected[raw["id"]], raw["bank_statement"]
        rows = [{**t, "party": re.sub(r"NACH (DR|RETURN) | EMI.*| INSUFFICIENT FUNDS", "", t["description"]) if t["kind"] in ("emi", "bounce") else ""}
                for t in true_rows(raw, want)]
        application = Application(application_date=applicants["application_date"], **raw["application"])
        slips = [SalarySlip(month=s["month"] + "-01", has_instruction_text="footer_note" in s, **{
            k: s[k] for k in ("employee_name", "employer", "joining_date", "salary_account_last4", "net_pay")}) for s in raw["salary_slips"]]
        statement = Statement(**{k: v for k, v in bank.items() if k != "transactions"}, closing_balance=rows[-1]["balance"], all_pages_readable=True, transactions=rows)
        facts = derive_facts(application, slips, statement, policy)
        a = assess(application, facts, policy)
        figures = {"proposed_emi": a.proposed_emi, "foir_percent": a.foir_percent, "eligible_amount": a.eligible_amount}
        got = {**{r.rule_id: r.result.value for r in a.rules}, **{k: None if v is None else f"{v:.2f}" for k, v in figures.items()}, "outcome": a.recommendation}
        true = {**want["rules"], **want["calculations"], "outcome": want["outcome"]}
        different = [f"{k}: {got[k]}, expected {v}" for k, v in true.items() if got[k] != v]
        wrong += bool(different)
        print(raw["id"], got["outcome"], "; ".join(different) or "rules, calculations and outcome all match")
    print(f"{len(applicants['applicants']) - wrong} of {len(applicants['applicants'])} cases match in full.")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--set", choices=("development", "holdout"), default="development")
    parser.add_argument("--model", choices=[m for p in PROVIDERS for m in get_args(Settings.model_fields[f"{p}_model"].annotation)])
    parser.add_argument("--wait", action="store_true")
    parser.add_argument("--true-facts", action="store_true")
    options = parser.parse_args()

    data, policy, settings = ROOT / "data" / options.set, load_policy(), Settings()
    applicants, answers = (json.loads((data / name).read_text(encoding="utf-8")) for name in ("applicants.json", "expected.json"))
    expected = {c["id"]: c for c in answers["cases"]}
    if unknown := set(options.cases) - set(expected):
        sys.exit(f"Unknown cases: {', '.join(sorted(unknown))}")
    if options.true_facts:
        return check_rules(applicants, expected, policy)
    model = options.model or getattr(settings, f"{settings.llm_provider}_model")
    key = getattr(settings, f"{provider_of(model)}_api_key")
    if key is None:
        sys.exit(f"{provider_of(model).upper()}_API_KEY is not set.")
    label = f"{options.set}-{model.split('/')[-1]}"
    llm = Recorder(key.get_secret_value(), model, ROOT / "docs" / "internal" / "evaluation" / f"{label}.jsonl", options.wait)
    code = hashlib.sha256(b"".join(p.read_bytes().replace(b"\r\n", b"\n") for p in sorted([*(ROOT / "backend/app").rglob("*.py"), *(ROOT / "backend/policy").glob("*.json")]))).hexdigest()[:12]
    chosen = [a for a in applicants["applicants"] if not options.cases or a["id"] in options.cases]
    done, stopped = [], None
    for raw in chosen:
        want = expected[raw["id"]]
        try:
            case = run_case(data / "pdfs" / raw["id"], raw, want, applicants["application_date"], llm, policy)
        except LimitReached as limit:
            stopped = str(limit)
            break
        done.append(case)
        wrong = [f"{k}: {case['rules'][k]}, expected {v}" for k, v in want["rules"].items() if case["rules"][k] != v]
        print(f"\n{raw['id']} {case['recommendation']} (expected {want['outcome']}), {case['model_seconds']}s, {case['prompt_tokens'] + case['completion_tokens']} tokens, note from {case['note']['source']}")
        for line in [*wrong, *case["fields"]["misses"], *case["problems"], *filter(None, [case["note"]["fallback_reason"]])]:
            print(f"  ! {line}", flush=True)
    unfinished = [a["id"] for a in chosen[len(done):]]
    summary = total(done)
    print("\n" + json.dumps(summary, indent=1))
    if unfinished:
        print(f"Not finished: {', '.join(unfinished)}. {stopped} Run the same command again later to continue.")
    if not options.cases:
        out = ROOT / "data" / "results" / f"{label}.json"
        out.parent.mkdir(exist_ok=True)
        out.write_text(json.dumps({
            "set": options.set, "model": model, "prompt_version": PROMPT_VERSION, "code": code, "policy": policy.version,
            "not_finished": unfinished, "stopped_because": stopped, "summary": summary, "cases": done,
        }, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print(f"Saved to {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
