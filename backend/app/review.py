"""Applies officer corrections to the facts that were read, and stores a new assessment."""

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.llm import LLMError
from app.notes import Note, draft_note
from app.tables import ApplicationRow, AssessmentRow, AuditEvent, FactCorrection, FactRow, Run
from app.underwriting.models import Application, Assessment, Facts
from app.underwriting.policy import Policy, assess

COUNTS = ("bounce_count", "employment_months")


class _NoModel:
    """A reassessment answers at once, so its note comes from the template instead of a model call."""
    name = model = "none"

    def complete(self, system, content, schema):
        raise LLMError("the file was assessed again after an officer's correction")


def to_domain(row: ApplicationRow) -> Application:
    return Application(**{k: getattr(row, k) for k in Application.model_fields})


def shown(key: str, value: Decimal | int | None) -> Decimal | None:
    """Money to two decimals, as the policy shows it. Exact values stay in the assessment's inputs."""
    if value is None:
        return None
    return Decimal(int(value)) if key in COUNTS else Decimal(value).quantize(Decimal("0.01"), ROUND_HALF_UP)


def latest_corrections(db: Session, application: ApplicationRow) -> dict[str, FactCorrection]:
    rows = db.scalars(
        select(FactCorrection).where(FactCorrection.application_id == application.id, FactCorrection.workspace_id == application.workspace_id)
        .order_by(FactCorrection.created_at)
    )
    return {c.key: c for c in rows}


def applies(correction: FactCorrection, fact: FactRow) -> bool:
    """A correction answers one particular reading. If a new run read something else, the officer must look again."""
    return correction.original_value == fact.value


def corrected_facts(base: Facts, facts: Sequence[FactRow], corrections: dict[str, FactCorrection], policy: Policy) -> Facts:
    values, missing = base.model_dump(), dict(base.missing)
    for fact in facts:
        correction = corrections.get(fact.key)
        if correction is None or not applies(correction, fact):
            continue
        missing.pop(fact.key, None)
        # The officer has settled which figure is right, so it is no longer disputed. R8 still shows the difference.
        if fact.key == "net_monthly_income":
            values["income_disputed"] = False
        if fact.key == "existing_emis":
            values["emis_disputed"] = False
        value = correction.corrected_value
        if value == correction.original_value:  # confirmed as read, so the exact figure stays
            continue
        if fact.key == "net_monthly_income":
            values["income_total"] = value * policy.statement_months
        else:
            values[fact.key] = int(value) if fact.key in COUNTS else value
    return Facts.model_validate(values | {"missing": missing})


def store_assessment(db: Session, row: ApplicationRow, run: Run, facts: Facts, assessment: Assessment, note: Note) -> AssessmentRow:
    figures = {k: getattr(assessment, k) for k in ("proposed_emi", "net_monthly_income", "foir_percent", "affordable_amount", "eligible_amount")}
    stored = AssessmentRow(
        workspace_id=row.workspace_id, application_id=row.id, run_id=run.id, policy_version=assessment.policy_version,
        inputs={"application": to_domain(row).model_dump(mode="json"), "facts": facts.model_dump(mode="json")},
        calculations={k: None if v is None else str(shown(k, v)) for k, v in figures.items()},
        rule_results=[r.model_dump(mode="json") for r in assessment.rules], recommendation=assessment.recommendation,
        draft_note=note.text, note_source=note.source, note_fallback_reason=note.fallback_reason,
    )
    db.add(stored)
    row.status = "assessed"
    db.flush()
    return stored


def reassess(db: Session, row: ApplicationRow, run: Run, facts: Sequence[FactRow], policy: Policy) -> AssessmentRow:
    used = corrected_facts(Facts.model_validate(run.result["facts"]), facts, latest_corrections(db, row), policy)
    assessment = assess(to_domain(row), used, policy)
    return store_assessment(db, row, run, used, assessment, draft_note(assessment, run.result["observations"], _NoModel()))


def record(db: Session, row: ApplicationRow, action: str, actor: str = "officer", **details) -> None:
    db.add(AuditEvent(workspace_id=row.workspace_id, application_id=row.id, actor=actor, action=action, details=details))
