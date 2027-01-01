"""Verified inputs and derived facts. None always means missing or unverified, never zero."""

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator


def _reject_float(value: Any) -> Any:
    if isinstance(value, (float, bool)):
        raise ValueError("money must be a Decimal, an integer or a string, not a float")
    return value


Money = Annotated[Decimal, BeforeValidator(_reject_float), Field(max_digits=14, decimal_places=2)]
PositiveMoney = Annotated[Money, Field(gt=0)]


class Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Application(Model):
    name: str = Field(min_length=1)
    date_of_birth: date
    employer: str = Field(min_length=1)
    application_date: date
    requested_amount: PositiveMoney
    tenure_months: int = Field(gt=0, strict=True)
    # An empty tuple is an explicit "no existing EMIs". None means the question was not answered.
    declared_emis: tuple[PositiveMoney, ...] | None

    @model_validator(mode="after")
    def _born_before_applying(self):
        if self.date_of_birth >= self.application_date:
            raise ValueError("date of birth must be before the application date")
        return self


class SalarySlip(Model):
    month: date  # any day in the month
    employee_name: str | None
    employer: str | None
    joining_date: date | None
    salary_account_last4: str | None
    net_pay: PositiveMoney | None
    has_instruction_text: bool = False


class Transaction(Model):
    date: date
    description: str
    amount: Money  # credits positive, debits negative
    balance: Money | None
    kind: Literal["salary", "emi", "bounce", "other"]
    party: str = ""  # lender, for EMIs and their returns

    @model_validator(mode="after")
    def _sign_matches_kind(self):
        if self.amount == 0:
            raise ValueError("a transaction amount cannot be zero")
        if self.kind == "emi" and (self.amount > 0 or not self.party.strip()):
            raise ValueError("an EMI must be a debit with a named lender")
        if self.kind in ("salary", "bounce") and self.amount < 0:
            raise ValueError(f"a {self.kind} entry must be a credit")
        return self


class Statement(Model):
    account_name: str | None
    account_last4: str | None
    period_start: date
    period_end: date
    opening_balance: Money | None
    closing_balance: Money | None
    all_pages_readable: bool
    transactions: tuple[Transaction, ...]  # oldest first
    gaps: tuple[str, ...] = ()  # why the rows may be incomplete or wrong
    has_instruction_text: bool = False

    @model_validator(mode="after")
    def _period_in_order(self):
        if self.period_start > self.period_end:
            raise ValueError("statement period ends before it starts")
        return self


class Facts(Model):
    age_at_application: int
    age_at_maturity: int
    employment_months: int | None
    # The window total, not the average: dividing by three first would break exact limits.
    income_total: PositiveMoney | None
    existing_emis: Annotated[Money, Field(ge=0)] | None
    average_balance: Decimal | None
    bounce_count: Annotated[int, Field(ge=0)] | None
    observed_emis: tuple[Money, ...] = ()
    income_disputed: bool = False
    emis_disputed: bool = False
    inconsistencies: tuple[str, ...] = ()  # every one still open
    disputes: dict[str, tuple[str, ...]] = {}  # fact name to the inconsistencies that are about that figure
    settled: tuple[str, ...] = ()  # closed by an officer's correction
    missing: dict[str, str] = {}  # fact name to reason


class Result(StrEnum):
    PASS = "PASS"
    REFER = "REFER"
    REJECT = "REJECT"
    NOT_EVALUATED = "NOT_EVALUATED"


class RuleResult(Model):
    rule_id: str
    name: str
    result: Result
    threshold: str | None = None  # None in assessments stored before these two were added
    actual: str | None = None  # None when the rule could not be checked
    explanation: str


class Assessment(Model):
    policy_version: str
    recommendation: Literal["APPROVE", "REFER", "REJECT"]
    rules: tuple[RuleResult, ...]
    proposed_emi: Decimal
    net_monthly_income: Decimal | None
    foir_percent: Decimal | None
    affordable_amount: Decimal | None
    eligible_amount: Decimal | None
