"""Exact loan arithmetic. Formulas and rounding are defined in docs/LENDING_POLICY.md."""

from calendar import monthrange
from collections import defaultdict
from collections.abc import Iterable
from datetime import date, timedelta
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal, localcontext


def emi(principal: Decimal, months: int, annual_rate_percent: Decimal) -> Decimal:
    """Monthly instalment on a reducing balance, to the nearest rupee."""
    if principal <= 0 or months <= 0 or annual_rate_percent <= 0:
        raise ValueError("principal, months and rate must be positive")
    with localcontext(prec=28):
        rate = annual_rate_percent / 1200
        growth = (1 + rate) ** months
        return (principal * rate * growth / (growth - 1)).quantize(Decimal(1), ROUND_HALF_UP)


def foir_percent(obligations: Decimal, income_total: Decimal, income_months: int) -> Decimal:
    """For display. Compare with within_foir, which does not divide."""
    if income_total <= 0:
        raise ValueError("income must be positive")
    with localcontext(prec=28):
        return obligations * 100 * income_months / income_total


def within_foir(obligations: Decimal, income_total: Decimal, income_months: int, limit_percent: Decimal) -> bool:
    return obligations * 100 * income_months <= limit_percent * income_total


def round_down(amount: Decimal, step: Decimal) -> Decimal:
    with localcontext(prec=28):
        return (amount / step).to_integral_value(ROUND_FLOOR) * step


def affordable_amount(
    existing_emis: Decimal,
    income_total: Decimal,
    income_months: int,
    tenure_months: int,
    annual_rate_percent: Decimal,
    limit_percent: Decimal,
    maximum: Decimal,
    step: Decimal,
) -> Decimal:
    """Largest multiple of step, up to maximum, whose rounded EMI stays within FOIR. Zero if none does."""
    amount = round_down(maximum, step)
    while amount > 0:
        obligations = existing_emis + emi(amount, tenure_months, annual_rate_percent)
        if within_foir(obligations, income_total, income_months, limit_percent):
            return amount
        amount -= step
    return Decimal(0)


def average_daily_balance(
    opening: Decimal, movements: Iterable[tuple[date, Decimal]], start: date, end: date
) -> Decimal:
    """Mean closing balance over every calendar day from start to end, both included.

    opening is the balance before the first movement. Movements before start still count towards it.
    """
    if start > end:
        raise ValueError("the period ends before it starts")
    balance = opening
    by_day: dict[date, Decimal] = defaultdict(Decimal)
    for day, amount in movements:
        if day < start:
            balance += amount
        else:
            by_day[day] += amount
    total, days = Decimal(0), (end - start).days + 1
    for offset in range(days):
        balance += by_day.get(start + timedelta(offset), Decimal(0))
        total += balance
    with localcontext(prec=28):
        return total / days


def add_months(day: date, months: int) -> date:
    """Uses the last day of the month when the date does not exist."""
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(year, month + 1, min(day.day, monthrange(year, month + 1)[1]))


def completed_years(born: date, on: date) -> int:
    return on.year - born.year - ((on.month, on.day) < (born.month, born.day))


def completed_months(start: date, end: date) -> int:
    if start > end:
        raise ValueError("start is after end")
    months = (end.year - start.year) * 12 + end.month - start.month
    return months - (add_months(start, months) > end)


def statement_months(application_date: date, count: int) -> list[date]:
    """First day of each complete calendar month before the application, oldest first."""
    first = application_date.replace(day=1)
    return [add_months(first, -back) for back in range(count, 0, -1)]
