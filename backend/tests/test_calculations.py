from datetime import date
from decimal import Decimal as D
from decimal import localcontext

import pytest

from app.underwriting.calculations import (
    add_months, affordable_amount, average_daily_balance, completed_months, completed_years, emi,
    foir_percent, round_down, statement_months, within_foir,
)

RATE = D(14)


@pytest.mark.parametrize("principal, months, expected", [
    (300000, 36, 10253), (500000, 48, 13663), (100000, 24, 4801), (50000, 12, 4489), (1000000, 60, 23268),
])
def test_emi(principal, months, expected):
    assert emi(D(principal), months, RATE) == expected


@pytest.mark.parametrize("principal, months", [(50000, 12), (300000, 36), (1000000, 60)])
def test_emi_repays_the_loan(principal, months):
    """Independent check: a month-by-month schedule ends at zero, within the effect of rounding to a rupee."""
    balance, instalment = D(principal), emi(D(principal), months, RATE)
    for _ in range(months):
        balance += balance * RATE / 1200 - instalment
    assert abs(balance) <= months


def test_emi_ignores_the_callers_decimal_precision():
    with localcontext(prec=4):
        assert emi(D(300000), 36, RATE) == 10253


@pytest.mark.parametrize("principal, months, rate", [(0, 12, 14), (-1, 12, 14), (1000, 0, 14), (1000, 12, 0)])
def test_emi_rejects_impossible_inputs(principal, months, rate):
    with pytest.raises(ValueError):
        emi(D(principal), months, D(rate))


@pytest.mark.parametrize("obligations, passes", [("29999.99", True), ("30000", True), ("30000.01", False)])
def test_foir_limit_is_exact(obligations, passes):
    assert within_foir(D(obligations), D(180000), 3, D(50)) is passes


def test_foir_limit_is_exact_when_the_average_does_not_terminate():
    # Income is 33,333.33...; 60% of it is exactly 20,000.
    assert within_foir(D(20000), D(100000), 3, D(60))
    assert not within_foir(D("20000.01"), D(100000), 3, D(60))


def test_foir_percent():
    assert foir_percent(D(15000), D(180000), 3) == 25
    with pytest.raises(ValueError):
        foir_percent(D(1), D(0), 3)


def afford(existing, income=60000, months=36):
    return affordable_amount(D(existing), D(income) * 3, 3, months, RATE, D(50), D(1000000), D(1000))


@pytest.mark.parametrize("existing, expected", [
    (19747, 300000), (19748, 299000), (0, 877000), (30000, 0), (45000, 0), (29999, 0),
])
def test_affordable_amount(existing, expected):
    assert afford(existing) == expected


def test_affordable_amount_is_the_largest_that_fits():
    amount = afford(12345)
    assert within_foir(12345 + emi(amount, 36, RATE), D(180000), 3, D(50))
    assert not within_foir(12345 + emi(amount + 1000, 36, RATE), D(180000), 3, D(50))


def test_affordable_amount_stops_at_the_maximum():
    assert afford(0, income=900000) == 1000000


def test_round_down():
    assert [round_down(D(v), D(1000)) for v in ("299999.99", "300000", "999")] == [299000, 300000, 0]


def test_average_balance_covers_every_day():
    # 100 for days 1 to 4, 50 for days 5 to 9, 150 on day 10.
    moves = [(date(2026, 6, 5), D(-50)), (date(2026, 6, 10), D(300)), (date(2026, 6, 10), D(-200))]
    assert average_daily_balance(D(100), moves, date(2026, 6, 1), date(2026, 6, 10)) == D(80)


def test_average_balance_without_transactions_is_the_opening_balance():
    assert average_daily_balance(D(700), [], date(2026, 6, 1), date(2026, 6, 30)) == 700


def test_average_balance_carries_earlier_and_ignores_later_movements():
    moves = [(date(2026, 5, 20), D(10)), (date(2026, 7, 1), D(999))]
    assert average_daily_balance(D(100), moves, date(2026, 6, 1), date(2026, 6, 30)) == 110


def test_average_balance_can_be_negative_or_a_single_day():
    day = date(2026, 6, 1)
    assert average_daily_balance(D(10), [(day, D(-30))], day, day) == -20
    with pytest.raises(ValueError):
        average_daily_balance(D(10), [], date(2026, 6, 2), day)


@pytest.mark.parametrize("day, months, expected", [
    (date(2027, 1, 31), 1, date(2027, 2, 28)), (date(2028, 1, 31), 1, date(2028, 2, 29)),
    (date(2028, 2, 29), 12, date(2029, 2, 28)), (date(2027, 12, 15), 1, date(2028, 1, 15)),
    (date(2027, 1, 1), -1, date(2026, 12, 1)),
])
def test_add_months(day, months, expected):
    assert add_months(day, months) == expected


@pytest.mark.parametrize("on, years", [(date(2027, 5, 9), 20), (date(2027, 5, 10), 21), (date(2027, 5, 11), 21)])
def test_completed_years(on, years):
    assert completed_years(date(2006, 5, 10), on) == years


def test_leap_day_birthday_counts_from_the_first_of_march():
    assert completed_years(date(2004, 2, 29), date(2027, 2, 28)) == 22
    assert completed_years(date(2004, 2, 29), date(2027, 3, 1)) == 23


@pytest.mark.parametrize("start, months", [
    (date(2026, 1, 3), 12), (date(2026, 1, 4), 12), (date(2026, 1, 5), 11), (date(2027, 1, 4), 0),
])
def test_completed_months(start, months):
    assert completed_months(start, date(2027, 1, 4)) == months


def test_completed_months_rejects_a_future_start():
    with pytest.raises(ValueError):
        completed_months(date(2027, 1, 5), date(2027, 1, 4))


def test_statement_months_cross_the_year():
    assert statement_months(date(2027, 1, 4), 3) == [date(2026, 10, 1), date(2026, 11, 1), date(2026, 12, 1)]
    assert statement_months(date(2027, 2, 28), 3)[0] == date(2026, 11, 1)
