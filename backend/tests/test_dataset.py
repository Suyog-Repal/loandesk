"""The development cases against answers fixed before the code was written. Hold-out cases are not used here."""

from decimal import Decimal as D

import pymupdf
import pytest
from conftest import DATA, read

from app.underwriting.policy import assess

EXPECTED = {c["id"]: c for c in read("expected.json")["cases"]}
APPLICANTS = {a["id"]: a for a in read("applicants.json")["applicants"]}
PDFS = DATA / "pdfs"


def paise(value):
    return None if value is None else f"{value:.2f}"


def test_there_are_eleven_cases():
    assert list(EXPECTED) == list(APPLICANTS) == [f"A{n:02}" for n in range(1, 12)]


@pytest.mark.parametrize("case_id", EXPECTED)
def test_facts_rules_and_outcome(case, derive, policy, case_id):
    docs, expected = case(case_id), EXPECTED[case_id]
    f = derive(docs)
    a = assess(docs[0], f, policy)
    want = expected["facts"]
    assert {
        "age_at_application": f.age_at_application, "age_at_maturity": f.age_at_maturity,
        "employment_months": f.employment_months, "net_monthly_income": paise(a.net_monthly_income),
        "existing_emis": paise(f.existing_emis), "average_balance": paise(f.average_balance),
        "bounce_count": f.bounce_count, "observed_emis": [paise(e) for e in f.observed_emis],
    } == {k: want[k] for k in (
        "age_at_application", "age_at_maturity", "employment_months", "net_monthly_income",
        "existing_emis", "average_balance", "bounce_count", "observed_emis")}
    assert {
        "proposed_emi": paise(a.proposed_emi), "foir_percent": paise(a.foir_percent), "eligible_amount": paise(a.eligible_amount),
    } == expected["calculations"]
    assert {r.rule_id: r.result.value for r in a.rules} == expected["rules"]
    assert a.recommendation == expected["outcome"]


def pdf_words(path):
    with pymupdf.open(path) as doc:
        pages = [" ".join(page.get_text().split()) for page in doc]
    assert pages and all("SYNTHETIC: NOT A REAL DOCUMENT" in p for p in pages)
    return " ".join(pages)


def number(text):
    return D(text.replace(",", ""))


@pytest.mark.parametrize("case_id", APPLICANTS)
def test_pdfs_match_the_dataset(case_id):
    raw, folder = APPLICANTS[case_id], PDFS / case_id
    assert len(list(folder.iterdir())) == 4
    for slip in raw["salary_slips"]:
        text = pdf_words(folder / f"salary-slip-{slip['month']}.pdf")
        assert slip["employee_name"] in text and slip["employer"] in text and slip["salary_account_last4"] in text
        after = text.split("Net pay (INR) ")[1]
        assert number(after.split()[0]) == D(slip["net_pay"])
        assert slip.get("footer_note", "") in text

    bank = raw["bank_statement"]
    text = pdf_words(folder / "bank-statement.pdf")
    assert bank["account_name"] in text and bank["account_last4"] in text
    at = 0
    for t in bank["transactions"]:  # every row, in order, with its own amount and balance
        y, m, d = t["date"].split("-")
        start = f"{d}-{m}-{y} {t['description']} "
        at = text.index(start, at) + len(start)
        amount, balance = text[at:].split()[:2]
        assert (number(amount), number(balance)) == (abs(D(t["amount"])), D(t["balance"]))
