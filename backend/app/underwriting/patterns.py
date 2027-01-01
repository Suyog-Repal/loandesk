"""Transaction patterns worth an officer's look. They inform the officer and never change a policy result."""

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import timedelta

from app.underwriting.models import Transaction
from app.underwriting.policy import inr

_SALARY = re.compile(r"\b(salary|sal|payroll|wages)\b", re.I)


def names_salary(text: str, employers: Iterable[str]) -> bool:
    folded = text.casefold()
    return bool(_SALARY.search(text)) or any(e.casefold() in folded for e in employers)


def transaction_patterns(rows: Sequence[Transaction], employers: Sequence[str]) -> list[str]:
    found = []
    salaries = [r for r in rows if r.kind == "salary"]
    for s in salaries:
        for r in rows:
            if r.kind == "other" and timedelta(0) <= r.date - s.date <= timedelta(3) and -r.amount * 10 >= s.amount * 9:
                found.append(f"A single payment of {inr(-r.amount)} on {r.date:%d %b %Y} moved out most of the salary received on {s.date:%d %b %Y}.")
        if not names_salary(s.description, employers):
            found.append(f"The salary credit on {s.date:%d %b %Y} does not mention salary or the employer.")
    if salaries:
        half = max(s.amount for s in salaries) / 2
        for r in rows:
            if r.kind == "other" and r.amount >= half:
                found.append(f"A credit of {inr(r.amount)} on {r.date:%d %b %Y} is large compared with salary. Its source is not known.")
    for (day, _, amount), count in Counter((r.date, r.description, r.amount) for r in rows).items():
        if count > 1:
            found.append(f"{count} identical transactions of {inr(abs(amount))} appear on {day:%d %b %Y}.")
    if overdrawn := {r.date for r in rows if r.balance is not None and r.balance < 0}:
        found.append(f"The balance went below zero on {len(overdrawn)} day{'s' if len(overdrawn) > 1 else ''}.")
    return found
