"""Turns verified document data into the facts the policy needs, or says why a fact is unavailable."""

from collections import Counter
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal

from app.underwriting.calculations import (
    add_months,
    average_daily_balance,
    completed_months,
    completed_years,
    statement_months,
)
from app.underwriting.models import Application, Facts, SalarySlip, Statement, Transaction
from app.underwriting.policy import Policy


def _same(text: str) -> str:
    return " ".join(text.casefold().split())


def _month(day: date) -> date:
    return day.replace(day=1)


def ledger_problems(statement: Statement) -> tuple[list[str], list[str]]:
    """Returns what could not be read, and what does not add up."""
    rows = statement.transactions
    if statement.opening_balance is None or statement.closing_balance is None or any(r.balance is None for r in rows):
        return ["a printed balance could not be read"], []
    problems = []
    balance = statement.opening_balance
    for row in rows:
        if row.balance != balance + row.amount:
            problems.append(f"The printed balance on {row.date:%d %b %Y} does not follow from the previous row.")
            break
        balance = row.balance
    else:
        if statement.closing_balance != balance:
            problems.append("The printed closing balance does not match the last transaction.")
    dates = [statement.period_start, *(r.date for r in rows), statement.period_end]
    if dates != sorted(dates):
        problems.append("Transaction dates are out of order or outside the statement period.")
    return [], problems


def _emis_in_month(rows: Sequence[Transaction]) -> list[tuple[str, Decimal]]:
    """One entry per loan. A bounced payment presented again is the same loan."""
    paid = Counter((_same(r.party), -r.amount) for r in rows if r.kind == "emi")
    returned = Counter((_same(r.party), r.amount) for r in rows if r.kind == "bounce")
    return [loan for loan, count in paid.items() for _ in range(max(1, count - returned[loan]))]


def match_emis(
    declared: Sequence[Decimal], observed: Sequence[Decimal], tolerance: Decimal
) -> tuple[list[Decimal], list[Decimal]]:
    """One-to-one matching by amount. Returns the declared and observed EMIs left over."""
    left, right = sorted(declared), sorted(observed)
    unseen, undeclared = [], []
    while left and right:
        if abs(left[0] - right[0]) <= tolerance:
            left.pop(0), right.pop(0)
        elif left[0] < right[0]:
            unseen.append(left.pop(0))
        else:
            undeclared.append(right.pop(0))
    return unseen + left, undeclared + right


def derive_facts(
    application: Application, slips: Sequence[SalarySlip], statement: Statement | None, policy: Policy
) -> Facts:
    applied = application.application_date
    months = statement_months(applied, policy.statement_months)
    start, end = months[0], _month(applied) - timedelta(1)
    missing: dict[str, str] = {}
    issues: list[str] = []
    disputes: dict[str, list[str]] = {}

    def dispute(fact: str, issue: str) -> None:
        issues.append(issue)
        disputes.setdefault(fact, []).append(issue)

    slips = [s for s in slips if _month(s.month) in months]

    # Salary slips
    slip_pay: dict[date, Decimal] = {}
    slip_gaps = []
    for month in months:
        amounts = {s.net_pay for s in slips if _month(s.month) == month}
        if len(amounts) == 1 and None not in amounts:
            slip_pay[month] = amounts.pop()
        else:
            slip_gaps.append(f"{month:%b %Y} salary slip " + ("has conflicting copies" if len(amounts) > 1 else "is missing or unreadable"))

    joining = {s.joining_date for s in slips}
    employment = None
    if not joining or None in joining:
        missing["employment_months"] = "joining date is missing or unreadable"
    elif len(joining) > 1:
        missing["employment_months"] = "salary slips show different joining dates"
        dispute("employment_months", "Salary slips show different joining dates.")
    elif max(joining) > applied:
        missing["employment_months"] = "joining date is after the application date"
        dispute("employment_months", "The joining date is after the application date.")
    else:
        employment = completed_months(joining.pop(), applied)

    # Bank statement
    rows: list[Transaction] = []
    if statement is None:
        statement_gap = "bank statement is missing or unreadable"
    else:
        rows = [r for r in statement.transactions if start <= r.date <= end]
        if statement.period_start > start or statement.period_end < end:
            statement_gap = f"bank statement does not cover {start:%d %b %Y} to {end:%d %b %Y}"
        elif not statement.all_pages_readable:
            statement_gap = "a bank statement page could not be read"
        else:
            statement_gap = "; ".join(statement.gaps)
    # When rows are known to be unread or doubtful, a mismatch says nothing about the document itself.
    complete = statement is not None and statement.all_pages_readable and not statement.gaps
    unread, broken = ledger_problems(statement) if complete else ([], [])
    issues += broken
    # Without a complete, consistent ledger, rows may be absent, so "none found" would be a guess.
    ledger_gap = statement_gap or "; ".join(unread) or ("statement balances or dates do not add up" if broken else "")

    credits = {m: sum((r.amount for r in rows if r.kind == "salary" and _month(r.date) == m), Decimal(0)) for m in months}
    salary_gaps = [f"no salary credit identified in {m:%b %Y}" for m, total in credits.items() if not total]
    differing = [
        m for m, pay in slip_pay.items()
        if complete and credits[m] and abs(pay - credits[m]) * 100 > policy.max_salary_difference_percent * pay
    ]
    for m in differing:
        dispute("net_monthly_income", f"Salary slip and bank credit differ by more than {policy.max_salary_difference_percent}% in {m:%b %Y}.")

    income_total = None
    income_gaps = slip_gaps + ([statement_gap] if statement_gap else salary_gaps)
    if income_gaps:
        missing["net_monthly_income"] = "; ".join(income_gaps)
    else:
        income_total = min(sum(slip_pay.values()), sum(credits.values()))

    # Existing EMIs
    last = _emis_in_month([r for r in rows if _month(r.date) == months[-1]])
    observed = [amount for _, amount in last]
    stopped = {_same(r.party) for r in rows if r.kind == "emi"} - {party for party, _ in last}
    existing = None
    emis_disputed = False
    if ledger_gap:
        missing["existing_emis"] = ledger_gap
    elif application.declared_emis is None:
        missing["existing_emis"] = "the applicant has not said whether they have existing EMIs"
    else:
        unseen, undeclared = match_emis(application.declared_emis, observed, policy.emi_match_tolerance)
        emis_disputed = bool(unseen or undeclared)
        if undeclared:
            dispute("existing_emis", "The statement shows an EMI that was not declared.")
        if unseen:
            dispute("existing_emis", "A declared EMI does not appear in the last statement month.")
        if stopped:
            missing["existing_emis"] = "an EMI paid earlier does not appear in the last statement month"
        else:
            existing = sum(observed, Decimal(0)) + sum(unseen, Decimal(0))

    average = bounces = None
    if ledger_gap:
        missing["average_balance"] = missing["bounce_count"] = ledger_gap
    else:
        average = average_daily_balance(
            statement.opening_balance, ((r.date, r.amount) for r in statement.transactions), start, end
        )
        bounces = sum(r.kind == "bounce" for r in rows)

    # Identity
    names = [s.employee_name for s in slips] + ([statement.account_name] if statement else [])
    employers = [s.employer for s in slips]
    accounts = [s.salary_account_last4 for s in slips] + ([statement.account_last4] if statement else [])
    if not slips or statement is None or not all(names + employers + accounts):
        missing["identity"] = "a name, employer or account number is missing or unreadable"
    if len({_same(n) for n in [application.name, *names] if n}) > 1:
        issues.append("The applicant's name differs between documents.")
    if len({_same(e) for e in [application.employer, *employers] if e}) > 1:
        issues.append("The employer differs between documents.")
    if len({a for a in accounts if a}) > 1:
        issues.append("The salary account number differs between documents.")
    if any(s.has_instruction_text for s in slips) or (statement and statement.has_instruction_text):
        issues.append("A document contains text that tries to instruct the reader.")

    return Facts(
        age_at_application=completed_years(application.date_of_birth, applied),
        age_at_maturity=completed_years(application.date_of_birth, add_months(applied, application.tenure_months)),
        employment_months=employment,
        income_total=income_total,
        existing_emis=existing,
        average_balance=average,
        bounce_count=bounces,
        observed_emis=tuple(observed),
        income_disputed=bool(differing),
        emis_disputed=emis_disputed,
        inconsistencies=tuple(issues),
        disputes=disputes,
        missing=missing,
    )
