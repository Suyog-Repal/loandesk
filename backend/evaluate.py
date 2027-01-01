"""Runs the development cases through the real model and compares them with the fixed answers.

Usage, from backend: .venv/Scripts/python evaluate.py [A01 A10 ...]
Needs GROQ_API_KEY. Uses about five model calls per case. Hold-out cases are not available here on purpose.
"""

import json
import sys
import time
from pathlib import Path

from app.config import Settings
from app.llm import LLMError, get_provider
from app.pipeline import Document, underwrite
from app.underwriting.models import Application
from app.underwriting.policy import load_policy

DATA = Path(__file__).parents[1] / "data" / "development"


def load(name: str) -> dict:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def main(wanted: list[str]) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    applicants, policy = load("applicants.json"), load_policy()
    expected = {c["id"]: c for c in load("expected.json")["cases"]}
    if unknown := set(wanted) - set(expected):
        sys.exit(f"Unknown cases: {', '.join(sorted(unknown))}")
    try:
        llm = get_provider(Settings())
    except LLMError as error:
        sys.exit(str(error))
    outcomes = matched_rules = wrong_approvals = cases = 0
    for raw in applicants["applicants"]:
        if wanted and raw["id"] not in wanted:
            continue
        want = expected[raw["id"]]
        docs = [
            Document(name=p.name, type="salary_slip" if p.name.startswith("salary") else "bank_statement", content=p.read_bytes())
            for p in sorted((DATA / "pdfs" / raw["id"]).iterdir())
        ]
        started = time.perf_counter()
        result = underwrite(Application(application_date=applicants["application_date"], **raw["application"]), docs, llm, policy)
        got = {r.rule_id: r.result.value for r in result.assessment.rules}
        different = [f"{k}: {got[k]}, expected {v}" for k, v in want["rules"].items() if got[k] != v]
        outcome = result.assessment.recommendation
        cases += 1
        outcomes += outcome == want["outcome"]
        matched_rules += len(got) - len(different)
        wrong_approvals += outcome == "APPROVE" != want["outcome"]
        print(f"\n=== {raw['id']} {outcome} (expected {want['outcome']}) in {time.perf_counter() - started:.0f}s")
        for line in [*different, *(f"{p.document}: {p.message}" for p in result.problems)]:
            print(f"  ! {line}")
        for r in result.records:
            value = "not available" if r.value is None else round(r.value, 2)
            print(f"  {r.key}: {value} [{r.status}, {len(r.evidence)} quotes]")
        print(f"  note: {result.note.source}" + (f", because {result.note.fallback_reason}" if result.note.fallback_reason else ""))
        print("\n".join(f"  | {line}" for line in result.note.text.splitlines()))
    print(f"\n{llm.name} {llm.model}. Wrong approvals: {wrong_approvals}. Outcomes: {outcomes}/{cases}. Rules: {matched_rules}/{9 * cases}.")


if __name__ == "__main__":
    main(sys.argv[1:])
