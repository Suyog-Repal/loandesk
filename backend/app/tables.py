"""Database tables. Every row below a workspace carries workspace_id, and composite keys stop links across workspaces."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, LargeBinary, Numeric, Text, UniqueConstraint, text,
)
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

Money = Numeric(14, 2)
Json = JSONB(none_as_null=True)
Moment = TIMESTAMP(timezone=True)
# The clock, not the start of the transaction, so that rows written together keep their order.
CLOCK = text("clock_timestamp()")
ACTIVE = "status IN ('queued', 'running')"


def one_of(column: str, *values: str) -> CheckConstraint:
    return CheckConstraint(f"{column} IN ({', '.join(repr(v) for v in values)})", name=column)


class Identified:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(Moment, server_default=CLOCK)


class Owned(Identified):
    """Belongs to an application, and through it to one workspace."""
    workspace_id: Mapped[uuid.UUID]
    application_id: Mapped[uuid.UUID]


def owned(*extra, sibling: tuple[str, str] | None = None) -> tuple:
    keys = [ForeignKeyConstraint(
        ["application_id", "workspace_id"], ["applications.id", "applications.workspace_id"],
        ondelete="CASCADE", onupdate="CASCADE")]  # an application moves to another workspace with everything in it
    if sibling:  # a row of the same application
        column, table = sibling
        keys.append(ForeignKeyConstraint([column, "application_id"], [f"{table}.id", f"{table}.application_id"], ondelete="CASCADE"))
    return (*keys, *extra)


class User(Identified, Base):
    __tablename__ = "users"
    google_sub: Mapped[str] = mapped_column(unique=True)  # Google's permanent id. An email address can change hands
    email: Mapped[str]
    name: Mapped[str]
    last_sign_in_at: Mapped[datetime] = mapped_column(Moment, server_default=CLOCK)


class UserSession(Identified, Base):
    """One signed-in browser. Deleting the row signs it out."""
    __tablename__ = "user_sessions"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime] = mapped_column(Moment, index=True)


class Workspace(Identified, Base):
    """Owns applications. Belongs to a user, or to whoever holds the guest cookie."""
    __tablename__ = "workspaces"
    __table_args__ = (CheckConstraint("(user_id IS NULL) <> (token_hash IS NULL)", name="one_owner"),)
    token_hash: Mapped[str | None] = mapped_column(unique=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    last_seen_at: Mapped[datetime] = mapped_column(Moment, server_default=CLOCK, index=True)


class ApplicationRow(Identified, Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id"),
        Index(None, "workspace_id", "created_at"),
        one_of("status", "draft", "processing", "assessed", "failed", "decided"),
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    name: Mapped[str]
    date_of_birth: Mapped[date]
    employer: Mapped[str]
    application_date: Mapped[date]
    requested_amount: Mapped[Decimal] = mapped_column(Money)
    tenure_months: Mapped[int]
    declared_emis: Mapped[list[str] | None] = mapped_column(Json)  # null means not answered; [] means none
    status: Mapped[str] = mapped_column(server_default="draft", default="draft")
    officer_note: Mapped[str | None] = mapped_column(Text)
    officer_note_for: Mapped[uuid.UUID | None]  # the assessment the officer was looking at


class DocumentRow(Owned, Base):
    __tablename__ = "documents"
    __table_args__ = owned(UniqueConstraint("application_id", "sha256"), one_of("type", "salary_slip", "bank_statement"))
    type: Mapped[str]
    filename: Mapped[str]
    sha256: Mapped[str]
    size: Mapped[int]
    page_count: Mapped[int]
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)


class Run(Owned, Base):
    __tablename__ = "processing_runs"
    __table_args__ = owned(
        UniqueConstraint("id", "application_id"),
        Index("uq_processing_runs_active", "application_id", unique=True, postgresql_where=text(ACTIVE)),
        one_of("status", "queued", "running", "succeeded", "failed"),
    )
    status: Mapped[str] = mapped_column(server_default="queued", default="queued")
    step: Mapped[str | None]
    attempt: Mapped[int] = mapped_column(server_default="0", default=0)
    lease_expires_at: Mapped[datetime | None] = mapped_column(Moment)
    finished_at: Mapped[datetime | None] = mapped_column(Moment)
    error_code: Mapped[str | None]
    error_message: Mapped[str | None]
    result: Mapped[dict[str, Any] | None] = mapped_column(Json)  # facts as derived, findings, every model call. Until it succeeds, only the calls

    @property
    def backup_model(self) -> str | None:
        return (self.result or {}).get("backup_model")


class ModelAnswer(Owned, Base):
    """Answers already paid for in an unfinished run. Deleted once a run succeeds."""
    __tablename__ = "model_answers"
    __table_args__ = owned(UniqueConstraint("application_id", "key"))
    key: Mapped[str]
    answer: Mapped[dict[str, Any]] = mapped_column(Json)  # with the call that produced it


class FactRow(Owned, Base):
    """What was read from the documents. Officer corrections are kept apart, in fact_corrections."""
    __tablename__ = "facts"
    __table_args__ = owned(
        UniqueConstraint("run_id", "key"), one_of("status", "verified", "unverified", "missing"),
        CheckConstraint("(value IS NOT NULL) = (status = 'verified')", name="value_only_when_verified"),
        sibling=("run_id", "processing_runs"),
    )
    run_id: Mapped[uuid.UUID]
    key: Mapped[str]
    value: Mapped[Decimal | None] = mapped_column(Numeric)
    status: Mapped[str]
    reason: Mapped[str | None]
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(Json)  # document id, page, quote and box of each source


class FactCorrection(Owned, Base):
    __tablename__ = "fact_corrections"
    __table_args__ = owned(Index(None, "application_id", "created_at"))
    key: Mapped[str]
    original_value: Mapped[Decimal | None] = mapped_column(Numeric)
    corrected_value: Mapped[Decimal] = mapped_column(Numeric)
    reason: Mapped[str] = mapped_column(Text)


class AssessmentRow(Owned, Base):
    """Only ever added. A change makes a new one."""
    __tablename__ = "assessments"
    __table_args__ = owned(
        UniqueConstraint("id", "application_id"), Index(None, "application_id", "created_at"),
        one_of("recommendation", "APPROVE", "REFER", "REJECT"), one_of("note_source", "model", "template"),
        sibling=("run_id", "processing_runs"),
    )
    run_id: Mapped[uuid.UUID]
    policy_version: Mapped[str]
    inputs: Mapped[dict[str, Any]] = mapped_column(Json)  # the application and facts exactly as used
    calculations: Mapped[dict[str, Any]] = mapped_column(Json)
    rule_results: Mapped[list[dict[str, Any]]] = mapped_column(Json)
    recommendation: Mapped[str]
    draft_note: Mapped[str] = mapped_column(Text)
    note_source: Mapped[str]
    note_fallback_reason: Mapped[str | None]


class DecisionRow(Owned, Base):
    __tablename__ = "decisions"
    __table_args__ = owned(
        UniqueConstraint("application_id"), one_of("outcome", "APPROVE", "REFER", "REJECT"), sibling=("assessment_id", "assessments"),
    )
    assessment_id: Mapped[uuid.UUID]
    outcome: Mapped[str]
    final_note: Mapped[str] = mapped_column(Text)
    override_reason: Mapped[str | None] = mapped_column(Text)


class AuditEvent(Owned, Base):
    __tablename__ = "audit_events"
    __table_args__ = owned(Index(None, "application_id", "created_at"), one_of("actor", "officer", "system"))
    actor: Mapped[str]
    action: Mapped[str]
    details: Mapped[dict[str, Any]] = mapped_column(Json)


class UsageCounter(Base):
    __tablename__ = "usage_counters"
    scope: Mapped[str] = mapped_column(primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)
    count: Mapped[int]
