"""The loan arithmetic worked out again with exact fractions and different methods, sharing no code with the app's own."""

import random
from datetime import date, timedelta
from decimal import Decimal as D
from fractions import Fraction as F

import pytest
from test_dataset import APPLICANTS, EXPECTED

from app.underwriting.calculations import affordable_amount, average_daily_balance, emi, within_foir

RATE = F(14, 1200)
DAYS = [date(2026, 10, 1) + timedelta(n) for n in range(92)]


def instalment(principal, months):
    """The payment whose present value is the loan: divide by the sum of discount factors instead of using the formula."""
    exact = F(principal) / sum(1 / (1 + RATE) ** n for n in range(1, months + 1))
    return int(exact + F(1, 2))


def largest_loan(existing, total, months):
    """Counts up from nothing, where the app counts down from the maximum."""
    amount = 0
    while amount < 1_000_000 and 6 * (existing + instalment(amount + 1000, months)) <= total:
        amount += 1000
    return amount


def balance_on(day, opening, rows):
    return F(opening) + sum(F(t["amount"]) for t in rows if date.fromisoformat(t["date"]) <= day)


def test_emi_for_random_loans():
    rng = random.Random(9)
    for _ in range(300):
        principal, months = rng.randint(50_000, 1_000_000), rng.randint(12, 60)
        assert emi(D(principal), months, D(14)) == instalment(principal, months), (principal, months)


def test_foir_and_affordable_amount_for_random_applicants():
    rng = random.Random(10)
    for _ in range(25):
        total, existing, months = rng.randint(75_000, 400_000), rng.randint(0, 30_000), rng.randint(12, 60)
        want = largest_loan(existing, total, months)
        assert affordable_amount(D(existing), D(total), 3, months, D(14), D(50), D(1_000_000), D(1000)) == want
        owed = existing + instalment(200_000, months)
        assert within_foir(D(owed), D(total), 3, D(50)) == (F(owed * 3, total) <= F(1, 2))


@pytest.mark.parametrize("case_id", APPLICANTS)
def test_expected_figures_follow_from_the_raw_data(case_id):
    raw, want = APPLICANTS[case_id], EXPECTED[case_id]
    bank, loan = raw["bank_statement"], raw["application"]
    amount, months = int(F(loan["requested_amount"])), loan["tenure_months"]
    assert instalment(amount, months) == F(want["calculations"]["proposed_emi"])
    if want["facts"]["average_balance"] is None:
        return
    mean = sum(balance_on(d, bank["opening_balance"], bank["transactions"]) for d in DAYS) / 92
    assert abs(mean - F(want["facts"]["average_balance"])) <= F(1, 200)
    assert average_daily_balance(
        D(bank["opening_balance"]), [(date.fromisoformat(t["date"]), D(t["amount"])) for t in bank["transactions"]], DAYS[0], DAYS[-1],
    ) == pytest.approx(D(mean.numerator) / D(mean.denominator), abs=D("1e-15"))
    total = min(sum(F(v) for v in want["facts"][k].values()) for k in ("slip_net_pay", "bank_salary_credits"))
    owed = F(want["facts"]["existing_emis"]) + instalment(amount, months)
    assert abs(owed * 300 / total - F(want["calculations"]["foir_percent"])) <= F(1, 200)
    eligible = min(largest_loan(F(want["facts"]["existing_emis"]), total, months), amount, 4 * total // 1000 * 1000)
    assert eligible == F(want["calculations"]["eligible_amount"])
