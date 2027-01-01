import json
import re
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest

from app.config import settings
from app.underwriting.facts import derive_facts
from app.underwriting.models import Application, Facts, SalarySlip, Statement
from app.underwriting.policy import load_policy

DATA = Path(__file__).parents[2] / "data" / "development"


def read(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def label(row):
    """True labels for the dataset's own wording. In the app the model labels rows; this never ships."""
    text = row["description"]
    if text.startswith("SALARY "):
        return {"kind": "salary"}
    if m := re.fullmatch(r"NACH RETURN (.+) INSUFFICIENT FUNDS", text):
        return {"kind": "bounce", "party": m[1]}
    if m := re.fullmatch(r"NACH DR (.+) EMI( RE-PRESENTED)?", text):
        return {"kind": "emi", "party": m[1]}
    return {"kind": "other"}


def documents(raw, application_date):
    application = Application(application_date=application_date, **raw["application"])
    slips = [
        SalarySlip(
            month=s["month"] + "-01",
            has_instruction_text="footer_note" in s,
            **{k: s[k] for k in ("employee_name", "employer", "joining_date", "salary_account_last4", "net_pay")},
        )
        for s in raw["salary_slips"]
    ]
    bank = raw["bank_statement"]
    statement = Statement(
        **{k: v for k, v in bank.items() if k != "transactions"},
        closing_balance=bank["transactions"][-1]["balance"],
        all_pages_readable=True,
        transactions=[{**t, **label(t)} for t in bank["transactions"]],
    )
    return application, slips, statement


@pytest.fixture(scope="session", autouse=True)
def no_real_services():
    """The tests must never use the database or keys in .env."""
    for name in ("database_url", "direct_database_url", "groq_api_key", "gemini_api_key", "google_client_id"):
        setattr(settings, name, None)


@pytest.fixture(scope="session")
def policy():
    return load_policy()


@pytest.fixture
def case():
    """Loads a development applicant by ID as (application, slips, statement)."""
    data = read("applicants.json")
    by_id = {a["id"]: a for a in data["applicants"]}
    return lambda case_id: documents(by_id[case_id], data["application_date"])


@pytest.fixture
def derive(policy):
    return lambda docs: derive_facts(*docs, policy)


@pytest.fixture
def application():
    return Application(
        name="Test Person", date_of_birth=date(1990, 1, 1), employer="Test Employer",
        application_date=date(2027, 1, 4), requested_amount=D(300000), tenure_months=36, declared_emis=(),
    )


@pytest.fixture
def facts():
    """Passes every rule. Tests change one value at a time."""
    return Facts(
        age_at_application=37, age_at_maturity=40, employment_months=60, income_total=D(180000),
        existing_emis=D(0), average_balance=D(50000), bounce_count=0,
    )
