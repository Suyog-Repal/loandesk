"""REST routes. Every query is limited to the caller's workspace, so another workspace's record looks like none at all."""

import hashlib
import unicodedata
import uuid
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Path, Query, Request, Response, UploadFile
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import auth, processing
from app.config import settings
from app.documents import MAX_BYTES, MAX_PAGES, DocumentError, parse_pdf, render_page
from app.errors import ApiError, ErrorBody
from app.review import COUNTS, corrections_in_use, latest_corrections, reassess, record, shown
from app.samples import samples
from app.schemas import (
    Activity, ActivityItem, ApplicationDetail, ApplicationIn, ApplicationList, ApplicationPatch, ApplicationSummary, ApplicationView, AssessmentView,
    AuditView, CorrectionView, DecisionIn, DecisionView, DifferenceView, DocumentType, DocumentView, FactIn, FactKey, FactView, NonceView, NoteIn, NoteView,
    RunView, SampleList, SampleView, SessionView, SignInIn, Status, UserView,
)
from app.tables import (
    ApplicationRow, AssessmentRow, AuditEvent, DecisionRow, DocumentRow, FactCorrection, FactRow, Run, User, Workspace,
)
from app.underwriting.models import Application
from app.underwriting.policy import Policy, load_policy
from app.workspace import Db, Owner, client_scope, resume_or_create_guest, signed_in, spend, workspace_of

router = APIRouter(prefix="/api", responses={"4XX": {"model": ErrorBody, "description": "Refused. The code says why."}})
NOTICE = "Demonstration only. Upload synthetic documents, never real ones."


# Shared steps

def owned_application(db: Session, workspace: Workspace, application_id: uuid.UUID, lock: Literal["write", "read"]) -> ApplicationRow:
    """Every change, here and in processing, takes the write lock first. A read lock therefore gives one consistent view."""
    row = db.scalar(
        select(ApplicationRow).where(ApplicationRow.id == application_id, ApplicationRow.workspace_id == workspace.id)
        .with_for_update(read=lock == "read").execution_options(populate_existing=True))
    if row is None:
        raise ApiError(404, "not_found", "The application was not found.")
    return row


def find_to_change(db: Db, workspace: Owner, application_id: uuid.UUID) -> ApplicationRow:
    row = owned_application(db, workspace, application_id, lock="write")
    if row.status == "decided":
        raise ApiError(409, "already_decided", "A decision has been recorded, so the application can no longer be changed.")
    return row


def not_processing(row: ApplicationRow) -> None:
    if row.status == "processing":
        raise ApiError(409, "processing", "The documents are being processed. Try again when that has finished.")


def assessed(row: ApplicationRow) -> None:
    not_processing(row)
    if row.status != "assessed":
        raise ApiError(409, "not_assessed", "Process the application first. Its details or documents may have changed.")


Editable = Annotated[ApplicationRow, Depends(find_to_change)]


def latest(db: Session, table, row: ApplicationRow, *conditions):
    return db.scalar(
        select(table).where(table.application_id == row.id, table.workspace_id == row.workspace_id, *conditions)
        .order_by(table.created_at.desc()).limit(1)
    )


def every(db: Session, table, row: ApplicationRow, *conditions):
    return db.scalars(
        select(table).where(table.application_id == row.id, table.workspace_id == row.workspace_id, *conditions).order_by(table.created_at)
    ).all()


def still_fits(row: ApplicationRow, policy_version: str | None) -> bool:
    """A result holds until the inputs or the policy change. A decided application keeps the one it was decided on."""
    return row.status == "decided" or row.status == "assessed" and policy_version == load_policy().version


def reviewed(db: Session, row: ApplicationRow, assessment_id: uuid.UUID) -> AssessmentRow:
    """The latest assessment, if that is the one the officer was looking at."""
    newest = latest(db, AssessmentRow, row)
    if newest.id != assessment_id:
        raise ApiError(409, "newer_assessment", "This is not the latest assessment. Review the latest one first.")
    if not still_fits(row, newest.policy_version):
        raise ApiError(409, "policy_changed", "The lending policy has changed since this assessment. Process the application again.")
    return newest


def checked(values: dict) -> ApplicationIn:
    try:
        application = ApplicationIn.model_validate(values)
    except ValidationError as error:
        raise ApiError(422, "invalid_request", "; ".join(f"{'.'.join(map(str, e['loc'])) or 'application'}: {e['msg']}" for e in error.errors())) from None
    policy = load_policy()
    if not policy.min_tenure_months <= application.tenure_months <= policy.max_tenure_months:
        raise ApiError(422, "invalid_request", f"tenure_months: must be {policy.min_tenure_months} to {policy.max_tenure_months}.")
    return application


def columns(application: Application) -> dict:
    """Ready for the table, where the declared EMIs are a JSON list."""
    values = {k: getattr(application, k) for k in Application.model_fields}
    emis = application.declared_emis
    return values | {"declared_emis": None if emis is None else [f"{e:.2f}" for e in emis]}


# Session

def held(db: Session, workspace: Workspace) -> int:
    return db.scalar(select(func.count()).select_from(ApplicationRow).where(ApplicationRow.workspace_id == workspace.id))


@router.post("/session", tags=["Session"], summary="Resume the signed-in session, or create or resume a guest workspace")
def start_session(db: Db, request: Request, response: Response) -> SessionView:
    """A guest gets an HttpOnly cookie. Whoever holds it holds the workspace; a lost cookie cannot be recovered."""
    session, created = signed_in(db, request), False
    if session:
        workspace = workspace_of(db, session.user_id)
    else:
        workspace, created = resume_or_create_guest(db, request, response)
    return SessionView(
        created=created, expires_after_days=settings.workspace_days, notice=NOTICE, applications=held(db, workspace),
        user=UserView.model_validate(db.get(User, session.user_id)) if session else None, google_client_id=settings.google_client_id,
    )


@router.post("/auth/nonce", tags=["Session"], summary="Prepare this browser for Google sign-in")
def start_sign_in(request: Request, response: Response) -> NonceView:
    """Give the nonce to Google's button. Only the browser that asked for it can then use the ID token."""
    return NonceView(nonce=auth.nonce_for(request, response))


@router.post("/auth/google", tags=["Session"], summary="Sign in with a Google ID token", status_code=204)
def sign_in(db: Db, request: Request, response: Response, body: SignInIn) -> None:
    """Creates the account the first time. Guest work is moved only if `bring_guest_work` is true and this browser holds the guest cookie."""
    auth.sign_in(db, request, response, body.credential, body.bring_guest_work)


@router.post("/auth/logout", tags=["Session"], summary="Sign out of this browser", status_code=204)
def sign_out(db: Db, request: Request, response: Response) -> None:
    auth.sign_out(db, request, response)


# Applications

@router.get("/applications", tags=["Applications"], summary="List applications, newest first")
def list_applications(db: Db, workspace: Owner, status: Status | None = None) -> ApplicationList:
    newest = (
        select(AssessmentRow).distinct(AssessmentRow.application_id).where(AssessmentRow.workspace_id == workspace.id)
        .order_by(AssessmentRow.application_id, AssessmentRow.created_at.desc()).subquery()
    )
    rows = db.execute(
        select(ApplicationRow, newest.c.recommendation, newest.c.calculations, newest.c.rule_results, newest.c.policy_version, DecisionRow.outcome)
        .outerjoin(newest, newest.c.application_id == ApplicationRow.id).outerjoin(DecisionRow, DecisionRow.application_id == ApplicationRow.id)
        .where(ApplicationRow.workspace_id == workspace.id).order_by(ApplicationRow.created_at.desc())
    ).all()
    counts: dict[str, int] = {}
    for row, *_ in rows:
        counts[row.status] = counts.get(row.status, 0) + 1
    items = []
    for row, recommendation, calculations, rules, version, outcome in rows:
        if status not in (None, row.status):
            continue
        current = still_fits(row, version)
        items.append(ApplicationSummary(
            **{k: getattr(row, k) for k in ("id", "name", "employer", "requested_amount", "tenure_months", "application_date", "status", "created_at")},
            outcome=outcome, recommendation=recommendation if current else None,
            foir_percent=calculations["foir_percent"] if current else None,
            open_rules=[r for r in rules if r["result"] != "PASS"] if current else [],
        ))
    return ApplicationList(counts=counts, items=items)


@router.get("/activity", tags=["Applications"], summary="Recent events across the workspace, newest first")
def activity(db: Db, workspace: Owner, limit: Annotated[int, Query(ge=1, le=100)] = 20) -> Activity:
    rows = db.execute(
        select(AuditEvent, ApplicationRow.name).join(ApplicationRow, ApplicationRow.id == AuditEvent.application_id)
        .where(ApplicationRow.workspace_id == workspace.id).order_by(AuditEvent.created_at.desc()).limit(limit)
    ).all()
    return Activity(items=[ActivityItem(**AuditView.model_validate(e).model_dump(), application_id=e.application_id, applicant=name) for e, name in rows])


def _add_application(db: Session, workspace: Workspace, values: dict, **details) -> ApplicationRow:
    application = checked(values)
    if db.get(Workspace, workspace.id, with_for_update=True) is None:  # two requests at once must not both pass the limit
        raise ApiError(401, "no_session", "This workspace has just been moved into an account.")
    if held(db, workspace) >= settings.max_applications:
        raise ApiError(409, "too_many_applications", f"A workspace holds up to {settings.max_applications} applications. Delete one first.")
    row = ApplicationRow(workspace_id=workspace.id, **columns(application))
    db.add(row)
    db.flush()
    record(db, row, "application_created", **details)
    return row


def _add_document(db: Session, row: ApplicationRow, type: str, filename: str, content: bytes, pages: int) -> DocumentRow:
    # shortcut: two uploads at once can pass the limit together by one file each, which the margin below 500 MB allows for.
    if (db.scalar(select(func.sum(DocumentRow.size))) or 0) + len(content) > settings.max_stored_mb * 1024 * 1024:
        raise ApiError(503, "storage_full", "The demonstration's storage is full. Delete applications you no longer need, or try again later.")
    document = DocumentRow(
        workspace_id=row.workspace_id, application_id=row.id, type=type, filename=filename,
        sha256=hashlib.sha256(content).hexdigest(), size=len(content), page_count=pages, content=content,
    )
    db.add(document)
    row.status = "draft"
    db.flush()
    record(db, row, "document_added", document_id=str(document.id), type=type)
    return document


@router.post("/applications", tags=["Applications"], summary="Create an application", status_code=201)
def create_application(db: Db, workspace: Owner, body: ApplicationIn) -> ApplicationView:
    row = _add_application(db, workspace, body.model_dump())
    db.commit()
    return ApplicationView.model_validate(row)


@router.get("/samples", tags=["Applications"], summary="Synthetic applicants to try")
def list_samples() -> SampleList:
    return SampleList(items=[SampleView(id=x.id, purpose=x.purpose, **{k: x.application[k] for k in ("name", "employer", "requested_amount", "tenure_months")}) for x in samples().values()])


@router.post("/applications/from-sample/{sample_id}", tags=["Applications"], summary="Create an application from a sample, with its documents", status_code=201)
def create_from_sample(db: Db, workspace: Owner, sample_id: str) -> ApplicationView:
    """Processing is not started, because each run uses some of the daily model quota."""
    sample = samples().get(sample_id)
    if sample is None:
        raise ApiError(404, "not_found", "The sample was not found.")
    row = _add_application(db, workspace, sample.application, sample=sample.id)
    for path in sample.files():
        content = path.read_bytes()
        kind = "salary_slip" if path.name.startswith("salary") else "bank_statement"
        _add_document(db, row, kind, path.name, content, len(parse_pdf(path.name, content)))
    db.commit()
    return ApplicationView.model_validate(row)


@router.get("/applications/{application_id}", tags=["Applications"], summary="View an application with everything known about it")
def get_application(db: Db, workspace: Owner, application_id: uuid.UUID) -> ApplicationDetail:
    """Poll this while the status is `processing`. Asking also picks up a run that was interrupted."""
    row = owned_application(db, workspace, application_id, lock="read")
    run = latest(db, Run, row)
    if run and db.scalar(select(Run.id).where(Run.id == run.id, processing.can_be_claimed())):
        processing.submit(run.id)
    assessment = latest(db, AssessmentRow, row)
    decision = latest(db, DecisionRow, row)
    source = db.get(Run, assessment.run_id) if assessment else None
    current = assessment is not None and still_fits(row, assessment.policy_version)
    return ApplicationDetail(
        application=ApplicationView.model_validate(row),
        documents=[DocumentView.model_validate(d) for d in every(db, DocumentRow, row)],
        run=RunView.model_validate(run) if run else None,
        facts=_facts(db, row, source) if source else [],
        assessment=_assessment(assessment, source, current) if assessment else None,
        officer_note=NoteView(
            text=row.officer_note, is_current=current and row.officer_note_for == assessment.id) if row.officer_note else None,
        decision=DecisionView.model_validate(decision) if decision else None,
    )


def _facts(db: Session, row: ApplicationRow, run: Run) -> list[FactView]:
    facts = every(db, FactRow, row, FactRow.run_id == run.id)
    corrections, in_use = latest_corrections(db, row), corrections_in_use(db, row, run, facts)
    views = []
    for fact in facts:
        correction = corrections.get(fact.key)
        used = fact.key in in_use
        views.append(FactView(
            key=fact.key, value=shown(fact.key, correction.corrected_value if used else fact.value),
            status="officer_confirmed" if used else fact.status, extracted_value=shown(fact.key, fact.value), reason=fact.reason,
            evidence=fact.evidence, differences=[DifferenceView(message=m, settled=used) for m in run.result["facts"].get("disputes", {}).get(fact.key, ())],
            needs_confirmation=correction is not None and not used,
            correction=correction and CorrectionView(
                corrected_value=shown(fact.key, correction.corrected_value), original_value=shown(fact.key, correction.original_value),
                reason=correction.reason, created_at=correction.created_at),
        ))
    return views


def _assessment(a: AssessmentRow, run: Run, current: bool) -> AssessmentView:
    return AssessmentView(
        rules=a.rule_results, is_current=current,
        **{k: getattr(a, k) for k in (
            "id", "policy_version", "recommendation", "calculations", "draft_note", "note_source", "note_fallback_reason", "created_at")},
        **{k: run.result[k] for k in ("observations", "problems", "instruction_evidence", "provider", "model", "prompt_version")},
        model_calls=run.result.get("calls", []),
    )


@router.patch("/applications/{application_id}", tags=["Applications"], summary="Change the applicant's details")
def update_application(db: Db, row: Editable, body: ApplicationPatch) -> ApplicationView:
    """Puts the application back to `draft`. It must be processed again before a decision."""
    not_processing(row)
    before = columns(checked({k: getattr(row, k) for k in Application.model_fields}))
    after = columns(checked({k: getattr(row, k) for k in Application.model_fields} | body.model_dump(exclude_unset=True)))
    changed = [k for k in after if after[k] != before[k]]
    if changed:
        for key in changed:
            setattr(row, key, after[key])
        row.status = "draft"
        record(db, row, "application_updated", fields=changed)
    db.commit()
    return ApplicationView.model_validate(row)


@router.delete("/applications/{application_id}", tags=["Applications"], summary="Delete an application and everything in it", status_code=204)
def delete_application(db: Db, workspace: Owner, application_id: uuid.UUID) -> None:
    """Also deletes its documents, decision and history. This cannot be undone."""
    db.delete(owned_application(db, workspace, application_id, lock="write"))
    db.commit()


# Documents

@router.post("/applications/{application_id}/documents", tags=["Documents"], summary="Upload a PDF", status_code=201)
def upload_document(
    db: Db, request: Request, row: Editable, file: Annotated[UploadFile, File(description="A text PDF, up to 5 MB and 20 pages.")],
    type: Annotated[DocumentType, Form()],
    synthetic_confirmed: Annotated[bool, Form(description="Must be true: the document is synthetic, not a real person's.")],
) -> DocumentView:
    """An application holds up to eight documents, and one bank statement."""
    not_processing(row)
    if not synthetic_confirmed:
        raise ApiError(422, "confirmation_required", "Confirm that the document is synthetic. Real documents are not allowed.")
    content = file.file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise ApiError(413, "too_large", "The file is larger than 5 MB.")
    try:
        pages = len(parse_pdf("upload", content))
    except DocumentError as error:
        raise ApiError(422, "invalid_document", str(error)) from None
    digest, existing = hashlib.sha256(content).hexdigest(), every(db, DocumentRow, row)
    if len(existing) >= settings.max_documents:
        raise ApiError(409, "too_many_documents", f"An application holds up to {settings.max_documents} documents.")
    if any(d.sha256 == digest for d in existing):
        raise ApiError(409, "duplicate_document", "This file has already been uploaded.")
    if type == "bank_statement" and any(d.type == type for d in existing):
        raise ApiError(409, "statement_exists", "There is already a bank statement. Remove it first.")
    spend(
        db, client_scope("upload-kb", request), settings.daily_upload_mb_per_ip * 1024,
        f"This address has uploaded its {settings.daily_upload_mb_per_ip} MB for today.", amount=-(-len(content) // 1024))
    name = "".join(c for c in (file.filename or "") if unicodedata.category(c)[0] != "C").replace("\\", "/").rsplit("/", 1)[-1].strip()
    document = _add_document(db, row, type, name[-150:] or "document.pdf", content, pages)
    db.commit()
    return DocumentView.model_validate(document)


def owned_document(db: Db, workspace: Owner, document_id: uuid.UUID) -> DocumentRow:
    document = db.scalar(select(DocumentRow).where(DocumentRow.id == document_id, DocumentRow.workspace_id == workspace.id))
    if document is None:
        raise ApiError(404, "not_found", "The document was not found.")
    return document


OwnedDocument = Annotated[DocumentRow, Depends(owned_document)]


@router.get(
    "/documents/{document_id}/file", tags=["Documents"], summary="View a PDF", response_class=Response,
    responses={200: {"content": {"application/pdf": {}}, "description": "The file as it was uploaded."}},
)
def get_file(document: OwnedDocument) -> Response:
    return Response(document.content, media_type="application/pdf", headers={
        "Content-Disposition": f"inline; filename*=UTF-8''{quote(document.filename)}",
        "X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store",
    })


@router.get(
    "/documents/{document_id}/pages/{page}", tags=["Documents"], summary="View one page as an image", response_class=Response,
    responses={200: {"content": {"image/png": {}}, "description": "Two pixels per PDF point, or 3400 pixels on the longest side if that is smaller."}},
)
def get_page(document: OwnedDocument, page: Annotated[int, Path(ge=1, le=MAX_PAGES)]) -> Response:
    """Evidence boxes can be drawn straight onto it."""
    try:
        image = render_page(document.content, page)
    except DocumentError as error:
        raise ApiError(404, "not_found", str(error)) from None
    return Response(image, media_type="image/png", headers={"Cache-Control": "private, max-age=300"})


@router.delete("/documents/{document_id}", tags=["Documents"], summary="Remove a document before a decision", status_code=204)
def delete_document(db: Db, workspace: Owner, document: OwnedDocument) -> None:
    """Puts the application back to `draft`."""
    row = find_to_change(db, workspace, document.application_id)
    not_processing(row)
    db.delete(document)
    row.status = "draft"
    record(db, row, "document_removed", document_id=str(document.id), type=document.type)
    db.commit()


# Underwriting

@router.post("/applications/{application_id}/process", tags=["Underwriting"], summary="Start or resume processing", status_code=202)
def process(db: Db, request: Request, row: Editable) -> RunView:
    """Returns at once. Calling it again returns the run already in progress. After a failure it starts a new run that reuses finished work."""
    run = latest(db, Run, row, Run.status.in_(("queued", "running")))
    if run is None:
        if not every(db, DocumentRow, row):
            raise ApiError(409, "no_documents", "Upload the salary slips and the bank statement first.")
        spend(db, f"run:workspace:{row.workspace_id}", settings.daily_runs_per_workspace, "This workspace has used its processing runs for today.")
        spend(db, client_scope("run", request), settings.daily_runs_per_ip, "Too many processing runs today from this address.")
        last = latest(db, Run, row)
        if not (row.status == "failed" and last and last.error_code == "model_unavailable"):  # finishing a counted run is not a new one
            spend(db, "run:all", settings.daily_runs, "The demonstration has used its processing runs for today. Try again tomorrow.")
        run = Run(workspace_id=row.workspace_id, application_id=row.id)
        db.add(run)
        row.status = "processing"
        db.flush()
        record(db, row, "processing_started", run_id=str(run.id))
    view = RunView.model_validate(run)
    db.commit()
    processing.submit(run.id)
    return view


@router.put("/applications/{application_id}/facts/{key}", tags=["Underwriting"], summary="Confirm or correct a fact, and assess again")
def correct_fact(db: Db, workspace: Owner, row: Editable, key: FactKey, body: FactIn) -> ApplicationDetail:
    """The value that was read is kept. The policy runs again and a new assessment is added."""
    assessed(row)
    run = db.get(Run, latest(db, AssessmentRow, row).run_id)
    facts = every(db, FactRow, row, FactRow.run_id == run.id)
    fact = next(f for f in facts if f.key == key)
    value = body.value
    if value is None or value == shown(key, fact.value):
        value = fact.value  # the exact figure, which may have more decimals than the one shown
    if value is None:
        raise ApiError(422, "value_required", "No value was read, so there is nothing to confirm. Enter the value.")
    if key in COUNTS and value != int(value):
        raise ApiError(422, "invalid_request", "value: must be a whole number.")
    if key in COUNTS and value > 1200:
        raise ApiError(422, "invalid_request", "value: is too high for this fact.")
    if value < 0 and key != "average_balance" or value == 0 and key == "net_monthly_income":
        raise ApiError(422, "invalid_request", "value: is too low for this fact.")
    confirmed = value == fact.value
    db.add(FactCorrection(
        workspace_id=row.workspace_id, application_id=row.id, key=key, original_value=fact.value, corrected_value=value, reason=body.reason))
    db.flush()
    stored = reassess(db, row, run, facts, load_policy())
    record(
        db, row, "fact_confirmed" if confirmed else "fact_corrected", key=key, original=None if fact.value is None else str(shown(key, fact.value)),
        value=str(shown(key, value)), reason=body.reason, assessment_id=str(stored.id), recommendation=stored.recommendation,
    )
    db.commit()
    return get_application(db, workspace, row.id)


@router.put("/applications/{application_id}/note", tags=["Underwriting"], summary="Save the officer's version of the note")
def save_note(db: Db, row: Editable, body: NoteIn) -> NoteView:
    """The drafted note is kept. This version becomes the final note if it was written for the latest assessment."""
    assessed(row)
    row.officer_note_for = reviewed(db, row, body.assessment_id).id
    row.officer_note = body.text
    record(db, row, "note_saved", assessment_id=str(body.assessment_id))
    db.commit()
    return NoteView(text=body.text, is_current=True)


@router.post("/applications/{application_id}/decision", tags=["Underwriting"], summary="Record the officer's final decision", status_code=201)
def decide(db: Db, row: Editable, body: DecisionIn) -> DecisionView:
    """Final. Afterwards the application can be viewed or deleted, but not changed."""
    assessed(row)
    assessment = reviewed(db, row, body.assessment_id)
    differs = body.outcome != assessment.recommendation
    if differs and not body.override_reason:
        raise ApiError(422, "override_reason_required", f"The recommendation is {assessment.recommendation}. Give a reason for a different decision.")
    decision = DecisionRow(
        workspace_id=row.workspace_id, application_id=row.id, assessment_id=assessment.id, outcome=body.outcome,
        final_note=row.officer_note if row.officer_note and row.officer_note_for == assessment.id else assessment.draft_note,
        override_reason=body.override_reason if differs else None,
    )
    db.add(decision)
    row.status = "decided"
    db.flush()
    record(
        db, row, "decision_recorded", outcome=body.outcome, recommendation=assessment.recommendation,
        assessment_id=str(assessment.id), override_reason=decision.override_reason,
    )
    db.commit()
    return DecisionView.model_validate(decision)


@router.get("/applications/{application_id}/audit", tags=["Underwriting"], summary="History, oldest first")
def audit(db: Db, workspace: Owner, application_id: uuid.UUID) -> list[AuditView]:
    return [AuditView.model_validate(e) for e in every(db, AuditEvent, owned_application(db, workspace, application_id, lock="read"))]


@router.get("/policy", tags=["Reference"], summary="The synthetic lending policy")
def policy() -> Policy:
    return load_policy()
