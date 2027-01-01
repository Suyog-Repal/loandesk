"""What the API accepts and returns. Money is sent as text, such as "25000.00", because JSON numbers lose precision."""

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.underwriting.models import Application, Model, Money, PositiveMoney, RuleResult

Status = Literal["draft", "processing", "assessed", "failed", "decided"]
DocumentType = Literal["salary_slip", "bank_statement"]
Outcome = Literal["APPROVE", "REFER", "REJECT"]
FactKey = Literal["net_monthly_income", "existing_emis", "average_balance", "bounce_count", "employment_months"]
NO_NUL = r"^[^\x00]*$"  # Postgres cannot store it
Name = Annotated[str, StringConstraints(strip_whitespace=True, pattern=NO_NUL, min_length=1, max_length=120)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, pattern=NO_NUL, min_length=3, max_length=1000)]
NoteText = Annotated[str, StringConstraints(strip_whitespace=True, pattern=NO_NUL, min_length=1, max_length=8000)]
INDIA = timezone(timedelta(hours=5, minutes=30))


class ApplicationIn(Application):
    name: Name
    employer: Name
    application_date: date = Field(default_factory=lambda: datetime.now(INDIA).date(), description="Defaults to today in India.")
    tenure_months: int = Field(strict=True, ge=1, le=600)
    declared_emis: tuple[PositiveMoney, ...] | None = Field(
        default=None, max_length=20, description="[] states that there are no existing EMIs. null means not answered, which leads to Refer.")


class ApplicationPatch(Model):
    """Send only the fields to change."""
    name: Name = None
    date_of_birth: date = None
    employer: Name = None
    application_date: date = None
    requested_amount: PositiveMoney = None
    tenure_months: int = Field(default=None, strict=True)
    declared_emis: tuple[PositiveMoney, ...] | None = None


class FactIn(Model):
    value: Money | None = Field(default=None, description="The correct value. Leave out to confirm the value that was read.")
    reason: Reason


class NoteIn(Model):
    assessment_id: uuid.UUID = Field(description="The assessment the note is about, normally the latest.")
    text: NoteText


class DecisionIn(Model):
    assessment_id: uuid.UUID = Field(description="The assessment the officer reviewed. Refused if a newer one exists.")
    outcome: Outcome
    override_reason: Reason | None = Field(default=None, description="Required when the outcome differs from the recommendation.")


class View(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserView(View):
    name: str
    email: str
    created_at: datetime


class SessionView(View):
    created: bool
    expires_after_days: int = Field(description="A guest workspace is deleted after this many days without use.")
    notice: str
    applications: int = Field(description="How many the workspace holds.")
    user: UserView | None = Field(description="Null for a guest.")
    google_client_id: str | None = Field(description="For Google's button. Null when sign-in is not set up.")


class NonceView(View):
    nonce: str


class SignInIn(Model):
    credential: str = Field(min_length=1, max_length=4096, description="The ID token from Google's button.")
    bring_guest_work: bool = Field(default=False, description="Move the applications of this browser's guest workspace into the account.")


class OpenRule(View):
    rule_id: str
    name: str
    result: Literal["REFER", "REJECT", "NOT_EVALUATED"]


class ApplicationSummary(View):
    id: uuid.UUID
    name: str
    employer: str
    requested_amount: Decimal
    tenure_months: int
    application_date: date
    status: Status
    recommendation: Outcome | None = Field(description="From the latest assessment, if it still fits the inputs.")
    outcome: Outcome | None
    foir_percent: Decimal | None = Field(description="From the same assessment as the recommendation.")
    open_rules: list[OpenRule] = Field(description="Rules of that assessment that did not pass.")
    created_at: datetime


class ApplicationList(View):
    items: list[ApplicationSummary]
    counts: dict[Status, int]


class ApplicationView(View):
    id: uuid.UUID
    name: str
    date_of_birth: date
    employer: str
    application_date: date
    requested_amount: Decimal
    tenure_months: int
    declared_emis: list[Decimal] | None
    status: Status
    created_at: datetime


class DocumentView(View):
    id: uuid.UUID
    type: DocumentType
    filename: str
    size: int
    page_count: int
    created_at: datetime


class RunView(View):
    id: uuid.UUID
    status: Literal["queued", "running", "succeeded", "failed"]
    step: Literal["reading_documents", "drafting_note"] | None
    backup_model: str | None = Field(description="Set while another model stands in for the first one.")
    attempt: int
    error_code: str | None
    error_message: str | None
    created_at: datetime
    finished_at: datetime | None


class EvidenceView(BaseModel):
    document: uuid.UUID
    page: int
    quote: str
    box: tuple[float, float, float, float] = Field(description="x0, y0, x1, y1 in PDF points from the top left.")


class CorrectionView(View):
    corrected_value: Decimal
    original_value: Decimal | None
    reason: str
    created_at: datetime


class DifferenceView(BaseModel):
    message: str
    settled: bool = Field(description="True once the officer has confirmed or corrected this fact.")


class FactView(BaseModel):
    key: FactKey
    value: Decimal | None = Field(description="The value in use, after any correction. null means not available, never zero.")
    status: Literal["verified", "officer_confirmed", "unverified", "missing"]
    extracted_value: Decimal | None
    reason: str | None = Field(description="Why no value could be read.")
    evidence: list[EvidenceView]
    correction: CorrectionView | None
    differences: list[DifferenceView] = Field(description="Where the sources disagree about this fact. Correcting the fact settles these and no others.")
    needs_confirmation: bool = Field(description="An earlier correction no longer applies, because a new run read a different value or found a new difference.")


class ProblemView(BaseModel):
    document: uuid.UUID
    message: str


class ModelCallView(BaseModel):
    stage: Literal["salary_slip", "bank_statement", "note"]
    provider: str
    model: str
    seconds: float
    prompt_tokens: int
    completion_tokens: int
    fallback_reason: str | None = Field(description="Why the first provider did not answer. Null when it did.")


class AssessmentView(BaseModel):
    id: uuid.UUID
    is_current: bool = Field(description="False once the application, its documents or the lending policy has changed.")
    policy_version: str
    recommendation: Outcome
    calculations: dict[str, Decimal | None]
    rules: list[RuleResult]
    observations: list[str] = Field(description="Points for the officer. They do not affect the recommendation.")
    problems: list[ProblemView]
    instruction_evidence: list[EvidenceView]
    draft_note: str
    note_source: Literal["model", "template"]
    note_fallback_reason: str | None
    provider: str = Field(description="Read the documents. Several are joined by 'and'.")
    model: str
    model_calls: list[ModelCallView] = Field(description="One per page read, then the note. Empty for runs from before this was recorded.")
    prompt_version: str
    created_at: datetime


class NoteView(BaseModel):
    text: str
    is_current: bool = Field(description="False if the note was written for an earlier assessment.")


class DecisionView(View):
    id: uuid.UUID
    assessment_id: uuid.UUID
    outcome: Outcome
    final_note: str
    override_reason: str | None
    created_at: datetime


class ApplicationDetail(BaseModel):
    application: ApplicationView
    documents: list[DocumentView]
    run: RunView | None
    facts: list[FactView]
    assessment: AssessmentView | None
    officer_note: NoteView | None
    decision: DecisionView | None


class AuditView(View):
    id: uuid.UUID
    actor: Literal["officer", "system"] = Field(description="'officer' is the account's owner, or whoever held the guest workspace.")
    action: str
    details: dict[str, Any]
    created_at: datetime


class ActivityItem(AuditView):
    application_id: uuid.UUID
    applicant: str


class Activity(BaseModel):
    items: list[ActivityItem]


class SampleView(BaseModel):
    id: str
    name: str
    employer: str
    requested_amount: Decimal
    tenure_months: int
    purpose: str = Field(description="What the case demonstrates.")


class SampleList(BaseModel):
    items: list[SampleView]
