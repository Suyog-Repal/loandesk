import json
from decimal import Decimal as D

import pytest
from pydantic import ValidationError

from app.underwriting.models import Application, Facts
from app.underwriting.policy import POLICY_FILE, Policy, assess, inr


@pytest.fixture
def run(application, facts, policy):
    """Assesses the passing case with changes. Application fields and facts are both accepted."""
    def _run(**changes):
        app_changes = {k: v for k, v in changes.items() if k in Application.model_fields}
        fact_changes = {k: v for k, v in changes.items() if k in Facts.model_fields}
        assert len(app_changes) + len(fact_changes) == len(changes)
        return assess(application.model_copy(update=app_changes), facts.model_copy(update=fact_changes), policy)
    return _run


def results(assessment):
    return {r.rule_id: r.result.value for r in assessment.rules}


def failures(assessment):
    return {k: v for k, v in results(assessment).items() if v != "PASS"}


def explain(assessment, rule_id):
    return next(r.explanation for r in assessment.rules if r.rule_id == rule_id)


def test_passing_case_is_approved_with_all_nine_rules(run):
    a = run()
    assert list(results(a)) == [f"R{n}" for n in range(1, 10)]
    assert a.recommendation == "APPROVE" and failures(a) == {}
    assert all(r.explanation for r in a.rules)
    assert (a.proposed_emi, a.net_monthly_income, a.eligible_amount) == (10253, 60000, 300000)


# Each limit is tried on both sides and exactly on it.
@pytest.mark.parametrize("change, expected", [
    ({"age_at_application": 20}, {"R1": "REJECT"}),
    ({"age_at_application": 21}, {}),
    ({"age_at_maturity": 60}, {}),
    ({"age_at_maturity": 61}, {"R1": "REJECT"}),
    ({"income_total": D("74999.99"), "requested_amount": D(100000)}, {"R2": "REJECT"}),
    ({"income_total": D(75000), "requested_amount": D(100000)}, {}),
    ({"income_total": D("75000.01"), "requested_amount": D(100000)}, {}),
    ({"existing_emis": D("19746.99")}, {}),
    ({"existing_emis": D(19747)}, {}),
    ({"existing_emis": D("19747.01")}, {"R3": "REFER"}),
    ({"bounce_count": 0}, {}),
    ({"bounce_count": 1}, {}),
    ({"bounce_count": 2}, {"R4": "REFER"}),
    ({"bounce_count": 3}, {"R4": "REJECT"}),
    ({"bounce_count": 4}, {"R4": "REJECT"}),
    ({"average_balance": D("10252.99")}, {"R5": "REFER"}),
    ({"average_balance": D(10253)}, {}),
    ({"average_balance": D("10253.01")}, {}),
    ({"average_balance": D(-500)}, {"R5": "REFER"}),
    ({"employment_months": 11}, {"R6": "REFER"}),
    ({"employment_months": 12}, {}),
    ({"employment_months": 13}, {}),
    ({"requested_amount": D("49999.99")}, {"R7": "REFER"}),
    ({"requested_amount": D(50000)}, {}),
    ({"requested_amount": D(1000000), "tenure_months": 60, "income_total": D(300000)}, {}),
    ({"requested_amount": D("1000000.01"), "tenure_months": 60, "income_total": D(300000)}, {"R7": "REFER"}),
    ({"requested_amount": D(720000), "tenure_months": 60}, {}),
    ({"requested_amount": D("720000.01"), "tenure_months": 60}, {"R7": "REFER"}),
    ({"inconsistencies": ("Something differs.",)}, {"R8": "REFER"}),
])
def test_rule_limits(run, change, expected):
    assert failures(run(**change)) == expected


def test_income_multiple_is_exact_when_the_average_does_not_terminate(run):
    # 1,00,000 / 3 x 12 is exactly 4,00,000. Dividing first would refer it.
    assert failures(run(income_total=D(100000), requested_amount=D(400000), tenure_months=60)) == {}


def test_foir_rejects_only_when_the_smallest_loan_does_not_fit(run):
    # EMI on 50,000 over 36 months is 1,709, so 28,291 is the most that leaves room for it.
    at_limit, over = run(existing_emis=D(28291)), run(existing_emis=D(28292))
    assert (at_limit.affordable_amount, results(at_limit)["R3"]) == (50000, "REFER")
    assert (over.affordable_amount, results(over)["R3"]) == (49000, "REJECT")


def test_foir_explains_a_miss_that_rounds_to_the_limit(run):
    a = run(existing_emis=D(19748))
    assert "FOIR is 50.00%" in explain(a, "R3") and "₹1 over the limit" in explain(a, "R3")
    assert a.eligible_amount == 299000


def test_eligible_amount_is_the_lowest_limit(run):
    assert run(requested_amount=D(250500)).eligible_amount == 250000
    assert run(requested_amount=D(900000), tenure_months=60, income_total=D(150000)).eligible_amount == 600000


def test_disputed_facts_refer_instead_of_rejecting(run):
    low = {"income_total": D(60000), "requested_amount": D(50000)}
    assert results(run(**low))["R2"] == "REJECT"
    assert results(run(**low, income_disputed=True))["R2"] == "REFER"
    for flag in ("income_disputed", "emis_disputed"):
        assert results(run(existing_emis=D(40000), **{flag: True}))["R3"] == "REFER"


@pytest.mark.parametrize("fact, key, not_evaluated", [
    ("income_total", "net_monthly_income", {"R2", "R3", "R7", "R8"}),
    ("existing_emis", "existing_emis", {"R3", "R8"}),
    ("average_balance", "average_balance", {"R5", "R8"}),
    ("bounce_count", "bounce_count", {"R4"}),
    ("employment_months", "employment_months", {"R6"}),
])
def test_a_missing_fact_is_never_zero(run, fact, key, not_evaluated):
    a = run(**{fact: None}, missing={key: "page 2 is unreadable"})
    assert a.recommendation == "REFER"
    assert failures(a) == {**{r: "NOT_EVALUATED" for r in not_evaluated}, "R9": "REFER"}
    assert all("page 2 is unreadable" in explain(a, r) for r in not_evaluated | {"R9"})
    if fact in ("income_total", "existing_emis"):
        assert a.foir_percent is a.affordable_amount is a.eligible_amount is None


def test_a_null_fact_without_a_reason_still_cannot_be_approved(run):
    for fact in ("income_total", "existing_emis", "average_balance", "bounce_count", "employment_months"):
        assert run(**{fact: None}).recommendation == "REFER"


def test_amount_outside_the_range_refers_even_without_income(run):
    assert results(run(income_total=None, requested_amount=D(2000000)))["R7"] == "REFER"


def test_precedence(run):
    assert run(bounce_count=3, average_balance=D(0)).recommendation == "REJECT"
    # A verified rejection stands even when something else is missing.
    assert run(age_at_maturity=61, income_total=None).recommendation == "REJECT"


@pytest.mark.parametrize("tenure, valid", [(11, False), (12, True), (60, True), (61, False)])
def test_tenure_outside_the_product_is_an_error(run, tenure, valid):
    if valid:
        run(tenure_months=tenure)
    else:
        with pytest.raises(ValueError, match="tenure"):
            run(tenure_months=tenure)


def test_limits_come_from_the_policy(application, facts, policy):
    strict = policy.model_copy(update={"min_monthly_income": D(60001), "version": "test"})
    a = assess(application, facts, strict)
    assert failures(a) == {"R2": "REJECT"} and a.policy_version == "test"


@pytest.mark.parametrize("change", [
    {"min_age": 70}, {"min_loan_amount": "2000000"}, {"reject_bounces": 1}, {"annual_rate_percent": "0"},
    {"max_foir_percent": 50.5}, {"max_foir_percent": "101"}, {"typo": 1},
])
def test_invalid_policy_files_are_refused(change):
    raw = json.loads(POLICY_FILE.read_text(encoding="utf-8"))
    Policy.model_validate(raw)
    with pytest.raises(ValidationError):
        Policy.model_validate(raw | change)


def test_policy_is_labelled_synthetic(policy):
    assert "synthetic" in policy.notice.lower()


def test_inr():
    assert [inr(D(v)) for v in ("0", "999", "1000", "100000", "1234567.5", "-12000")] == [
        "₹0", "₹999", "₹1,000", "₹1,00,000", "₹12,34,567.50", "-₹12,000"]


def test_every_rule_states_its_requirement_and_the_actual_value(run):
    shown = {r.rule_id: (r.threshold, r.actual) for r in run(average_balance=None, bounce_count=2, existing_emis=D("19747.01")).rules}
    assert shown["R2"] == ("At least ₹25,000", "₹60,000")
    assert shown["R3"] == ("At most 50%", "50.00%, ₹0.01 over")
    assert shown["R4"] == ("At most 1", "2")
    assert shown["R5"] == ("At least ₹10,253", None)  # not available, which is not zero
    assert all(threshold for threshold, _ in shown.values()) and len(shown) == 9
