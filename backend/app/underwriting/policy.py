"""The nine synthetic policy rules. Limits come from backend/policy, wording and precedence from here."""

from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Self

from pydantic import Field, model_validator

from app.underwriting.calculations import affordable_amount, emi, foir_percent, round_down, within_foir
from app.underwriting.models import Application, Assessment, Facts, Model, Money, PositiveMoney, Result, RuleResult

POLICY_FILE = Path(__file__).parents[2] / "policy" / "demo-1.0.json"
PASS, REFER, REJECT, NOT_EVALUATED = Result.PASS, Result.REFER, Result.REJECT, Result.NOT_EVALUATED


class Policy(Model):
    version: str
    notice: str
    annual_rate_percent: PositiveMoney
    min_tenure_months: int = Field(gt=0)
    max_tenure_months: int
    statement_months: int = Field(gt=0)
    min_age: int = Field(ge=18)
    max_age_at_maturity: int
    min_monthly_income: PositiveMoney
    max_foir_percent: PositiveMoney = Field(le=100)
    max_bounces: int = Field(ge=0)
    reject_bounces: int
    min_balance_in_emis: PositiveMoney
    min_employment_months: int = Field(ge=0)
    min_loan_amount: PositiveMoney
    max_loan_amount: PositiveMoney
    max_income_multiple: PositiveMoney
    max_salary_difference_percent: PositiveMoney
    loan_amount_step: PositiveMoney
    emi_match_tolerance: Money = Field(ge=0)

    @model_validator(mode="after")
    def _limits_in_order(self) -> Self:
        pairs = [
            (self.min_tenure_months, self.max_tenure_months),
            (self.min_age, self.max_age_at_maturity),
            (self.min_loan_amount, self.max_loan_amount),
            (self.max_bounces + 1, self.reject_bounces),
        ]
        if any(low > high for low, high in pairs):
            raise ValueError("a policy minimum is above its maximum")
        return self


def load_policy(path: Path = POLICY_FILE) -> Policy:
    return Policy.model_validate_json(path.read_text(encoding="utf-8"))


def inr(amount: Decimal) -> str:
    """₹12,34,567 or ₹12,34,567.50"""
    whole, paise = f"{abs(amount).quantize(Decimal('0.01'), ROUND_HALF_UP)}".split(".")
    head, tail = whole[:-3], whole[-3:]
    groups = [head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1]
    return ("-" if amount < 0 else "") + "₹" + ",".join([*groups, tail]) + ("" if paise == "00" else f".{paise}")


def assess(application: Application, facts: Facts, policy: Policy) -> Assessment:
    tenure = application.tenure_months
    if not policy.min_tenure_months <= tenure <= policy.max_tenure_months:
        raise ValueError(f"tenure must be {policy.min_tenure_months} to {policy.max_tenure_months} months")

    amount, months = application.requested_amount, policy.statement_months
    total, existing = facts.income_total, facts.existing_emis
    income = None if total is None else total / months
    instalment = emi(amount, tenure, policy.annual_rate_percent)
    rules: list[RuleResult] = []

    def add(rule_id: str, name: str, result: Result, threshold: str, actual: str | None, explanation: str) -> None:
        rules.append(RuleResult(rule_id=rule_id, name=name, result=result, threshold=threshold, actual=actual, explanation=explanation))

    def unavailable(*names: str) -> str:
        reasons = dict.fromkeys(facts.missing.get(n, f"{n} is not available") for n in names)
        return "Could not be checked: " + "; ".join(reasons) + "."

    # R1
    ages = f"Age {facts.age_at_application} at application and {facts.age_at_maturity} at maturity"
    ok = facts.age_at_application >= policy.min_age and facts.age_at_maturity <= policy.max_age_at_maturity
    add("R1", "Age", PASS if ok else REJECT, f"{policy.min_age} to {policy.max_age_at_maturity}",
        f"{facts.age_at_application}, and {facts.age_at_maturity} at maturity", f"{ages}. Allowed: {policy.min_age} to {policy.max_age_at_maturity}.")

    # R2. A rejection may not rest on a disputed figure.
    needed = f"At least {inr(policy.min_monthly_income)}"
    if total is None:
        add("R2", "Income", NOT_EVALUATED, needed, None, unavailable("net_monthly_income"))
    else:
        ok = total >= policy.min_monthly_income * months
        result = PASS if ok else REFER if facts.income_disputed else REJECT
        text = f"Net monthly income is {inr(income)}. Minimum: {inr(policy.min_monthly_income)}."
        add("R2", "Income", result, needed, inr(income), text + (" The income sources disagree." if facts.income_disputed else ""))

    # R3
    foir = affordable = eligible = None
    needed = f"At most {policy.max_foir_percent}%"
    if total is None or existing is None:
        gaps = [n for n, v in (("net_monthly_income", total), ("existing_emis", existing)) if v is None]
        add("R3", "FOIR", NOT_EVALUATED, needed, None, unavailable(*gaps))
    else:
        obligations = existing + instalment
        foir = foir_percent(obligations, total, months)
        affordable = affordable_amount(
            existing, total, months, tenure, policy.annual_rate_percent,
            policy.max_foir_percent, policy.max_loan_amount, policy.loan_amount_step,
        )
        eligible = round_down(min(affordable, amount, policy.max_income_multiple * total / months), policy.loan_amount_step)
        gap = policy.max_foir_percent * total / (100 * months) - obligations
        shown = f"{foir.quantize(Decimal('0.01'), ROUND_HALF_UP)}%"
        text = (
            f"FOIR is {shown}. Limit: {policy.max_foir_percent}%. "
            f"Monthly obligations are {inr(abs(gap))} {'under' if gap >= 0 else 'over'} the limit."
        )
        if within_foir(obligations, total, months, policy.max_foir_percent):
            result = PASS
        else:
            shown += f", {inr(-gap)} over"  # 50.0017% is shown as 50.00%, which alone would look like a pass
            text += f" Affordable amount: {inr(affordable)}."
            disputed = facts.income_disputed or facts.emis_disputed
            result = REFER if disputed or affordable >= policy.min_loan_amount else REJECT
        add("R3", "FOIR", result, needed, shown, text)

    # R4
    needed = f"At most {policy.max_bounces}"
    if facts.bounce_count is None:
        add("R4", "Bounced payments", NOT_EVALUATED, needed, None, unavailable("bounce_count"))
    else:
        count = facts.bounce_count
        result = PASS if count <= policy.max_bounces else REFER if count < policy.reject_bounces else REJECT
        add("R4", "Bounced payments", result, needed, str(count), f"{count} in {months} months. Up to {policy.max_bounces} passes; {policy.reject_bounces} or more rejects.")

    # R5
    needed = instalment * policy.min_balance_in_emis
    if facts.average_balance is None:
        add("R5", "Average balance", NOT_EVALUATED, f"At least {inr(needed)}", None, unavailable("average_balance"))
    else:
        result = PASS if facts.average_balance >= needed else REFER
        add("R5", "Average balance", result, f"At least {inr(needed)}", inr(facts.average_balance), f"Average daily balance is {inr(facts.average_balance)}. Minimum: {inr(needed)}.")

    # R6
    needed = f"At least {policy.min_employment_months} months"
    if facts.employment_months is None:
        add("R6", "Employment", NOT_EVALUATED, needed, None, unavailable("employment_months"))
    else:
        result = PASS if facts.employment_months >= policy.min_employment_months else REFER
        add("R6", "Employment", result, needed, f"{facts.employment_months} months", f"{facts.employment_months} completed months in the current job. Minimum: {policy.min_employment_months}.")

    # R7
    in_range = policy.min_loan_amount <= amount <= policy.max_loan_amount
    limits = f"Allowed: {inr(policy.min_loan_amount)} to {inr(policy.max_loan_amount)}, and at most {policy.max_income_multiple} times monthly income."
    needed = f"{inr(policy.min_loan_amount)} to {inr(policy.max_loan_amount)}, and at most {policy.max_income_multiple} times income"
    if in_range and total is None:
        add("R7", "Loan amount", NOT_EVALUATED, needed, inr(amount), unavailable("net_monthly_income"))
    else:
        ok = in_range and amount * months <= policy.max_income_multiple * total
        add("R7", "Loan amount", PASS if ok else REFER, needed, inr(amount), f"Requested {inr(amount)}. {limits}")

    # R8
    compared = [n for n in ("net_monthly_income", "existing_emis", "average_balance", "identity") if n in facts.missing]
    needed, settled = "No open differences", " Settled by the officer: " + " ".join(facts.settled) if facts.settled else ""
    if facts.inconsistencies:
        add("R8", "Consistency", REFER, needed, f"{len(facts.inconsistencies)} open", "Needs review: " + " ".join(facts.inconsistencies) + settled)
    elif compared:
        add("R8", "Consistency", NOT_EVALUATED, needed, None, unavailable(*compared) + settled)
    else:
        add("R8", "Consistency", PASS, needed, "None open", f"Nothing is left to review.{settled}" if settled else "The documents and application agree.")

    # R9
    if facts.missing:
        reasons = "; ".join(dict.fromkeys(facts.missing.values()))
        add("R9", "Completeness", REFER, "Nothing missing", f"{len(facts.missing)} missing", f"Not available: {reasons}.")
    else:
        add("R9", "Completeness", PASS, "Nothing missing", "None missing", "Every required document and fact is available.")

    results = {r.result for r in rules}
    recommendation = "REJECT" if REJECT in results else "APPROVE" if results == {PASS} else "REFER"
    return Assessment(
        policy_version=policy.version, recommendation=recommendation, rules=tuple(rules), proposed_emi=instalment,
        net_monthly_income=income, foir_percent=foir, affordable_amount=affordable, eligible_amount=eligible,
    )
