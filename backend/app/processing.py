"""Runs the underwriting pipeline in the background. All state is in the database, so a run survives a restart."""

import hashlib
import json
import logging
import queue
import threading
import uuid
from datetime import UTC, datetime, timedelta
from typing import NamedTuple

from pydantic import BaseModel
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import undefer

from app.config import settings
from app.db import open_session
from app.errors import where
from app.extraction import PROMPT_VERSION, SlipPage, StatementPage
from app.llm import FallbackProvider, LLMError, LLMProvider, LLMUnavailable, get_provider
from app.notes import NoteAnswer
from app.pipeline import Document, Underwriting, underwrite
from app.review import corrections_in_use, record, reassess, store_assessment, to_domain
from app.tables import ApplicationRow, DocumentRow, FactRow, ModelAnswer, Run
from app.underwriting.policy import load_policy

log = logging.getLogger("loandesk")
MAX_ATTEMPTS = 3
STAGES = {SlipPage: "salary_slip", StatementPage: "bank_statement", NoteAnswer: "note"}
LEASE, HEARTBEAT = timedelta(seconds=90), 30


class RunFailed(Exception):
    """Ends the run with a reason the officer can act on. Finished model calls are kept for the next try."""

    def __init__(self, code: str, message: str):
        self.code, self.message = code, message


class LeaseLost(Exception):
    """Another worker has taken over, or the application was deleted."""


class Claim(NamedTuple):
    run_id: uuid.UUID
    attempt: int
    application_id: uuid.UUID


def can_be_claimed():
    return or_(Run.status == "queued", (Run.status == "running") & (Run.lease_expires_at < func.now()))


def _held(claim: Claim):
    return (Run.id == claim.run_id, Run.attempt == claim.attempt, Run.status == "running")


class RecordedLLM:
    """Keeps each answer as it arrives, and who gave it, so that a repeated attempt does not pay for it again."""
    last = None

    def __init__(self, inner: LLMProvider, claim: Claim):
        self.inner, self.claim, self.calls = inner, claim, []
        if isinstance(inner, FallbackProvider):
            inner.on_switch = self._progress

    def _readers(self, field: str) -> str:
        """Who read the documents. The note may come from another model, and has its own entry in calls."""
        return " and ".join(dict.fromkeys(c[field] for c in self.calls if c["stage"] != "note")) or getattr(self.inner, field.replace("provider", "name"))

    @property
    def name(self) -> str:
        return self._readers("provider")

    @property
    def model(self) -> str:
        return self._readers("model")

    def _progress(self, backup_model: str | None) -> None:
        with open_session() as db:
            db.execute(update(Run).where(*_held(self.claim)).values(result={"calls": self.calls, "backup_model": backup_model}))
            db.commit()

    def _note_call(self, schema: type[BaseModel]) -> dict | None:
        if self.inner.last is None:
            return None
        self.calls.append(call := {"stage": STAGES[schema], **self.inner.last.model_dump()})
        self._progress(call["model"] if call["fallback_reason"] else None)
        return call

    def _key(self, system: str, content: str, schema: type[BaseModel]) -> str:
        if content.startswith("PAGE "):  # the marker lines around a page are random each time
            content = content.split("\n", 1)[1].rsplit("\n", 1)[0]
        # Without the provider: finished work counts whichever model did it.
        parts = [PROMPT_VERSION, schema.__name__, system, content]
        return hashlib.sha256(json.dumps(parts).encode()).hexdigest()

    def complete[T: BaseModel](self, system: str, content: str, schema: type[T]) -> T:
        c, key = self.claim, self._key(system, content, schema)
        step = "drafting_note" if schema is NoteAnswer else "reading_documents"
        with open_session() as db:
            if not db.execute(update(Run).where(*_held(c)).values(step=step)).rowcount:
                raise LeaseLost
            saved = db.scalar(select(ModelAnswer.answer).where(ModelAnswer.application_id == c.application_id, ModelAnswer.key == key))
            db.commit()
        if saved is not None:
            if saved["call"]:
                self.calls.append(saved["call"])
            return schema.model_validate(saved["answer"])
        try:
            answer = self.inner.complete(system, content, schema)
        except LLMUnavailable as error:
            if schema is NoteAnswer:
                raise  # the template note stands in
            when = "in a minute or two" if error.retry_after is not None and error.retry_after <= 120 else "later"
            raise RunFailed("model_unavailable", f"{error} Try again {when}; finished work is kept.") from None
        except LLMError:
            self._note_call(schema)
            raise
        call = self._note_call(schema)
        with open_session() as db:
            db.execute(insert(ModelAnswer).values(
                # Looked up now, because a guest who signs in meanwhile takes the application to another workspace.
                workspace_id=select(ApplicationRow.workspace_id).where(ApplicationRow.id == c.application_id).scalar_subquery(),
                application_id=c.application_id, key=key, answer={"answer": answer.model_dump(mode="json"), "call": call},
            ).on_conflict_do_nothing())
            db.commit()
        return answer


def _claim(run_id: uuid.UUID) -> Claim | None:
    with open_session() as db:
        found = db.execute(
            update(Run).where(Run.id == run_id, can_be_claimed(), Run.attempt < MAX_ATTEMPTS)
            .values(status="running", attempt=Run.attempt + 1, lease_expires_at=func.now() + LEASE)
            .returning(Run.id, Run.attempt, Run.application_id)
        ).one_or_none()
        db.commit()
        if found:
            return Claim(*found)
        run = db.scalar(select(Run).where(Run.id == run_id, can_be_claimed()))
    if run:
        _finish_failed(run.id, run.attempt, run.application_id, "interrupted", "Processing stopped unexpectedly several times.")
    return None


def _finish_failed(run_id: uuid.UUID, attempt: int, application_id: uuid.UUID, code: str, message: str) -> None:
    with open_session() as db:
        row = db.get(ApplicationRow, application_id, with_for_update=True)
        ended = db.execute(
            update(Run).where(Run.id == run_id, Run.attempt == attempt, Run.status.in_(("queued", "running")))
            .values(status="failed", error_code=code, error_message=message, finished_at=func.now())
        ).rowcount
        if row and ended:
            row.status = "failed"
            record(db, row, "processing_failed", "system", run_id=str(run_id), code=code)
            db.commit()


def _save(claim: Claim, result: Underwriting, calls: list[dict]) -> None:
    """Everything or nothing, and only while this worker still holds the run."""
    policy = load_policy()
    with open_session() as db:
        row = db.get(ApplicationRow, claim.application_id, with_for_update=True)
        run = db.scalar(select(Run).where(*_held(claim)).with_for_update())
        if row is None or run is None:
            raise LeaseLost
        run.status, run.step, run.finished_at = "succeeded", None, datetime.now(UTC)
        run.result = {
            "facts": result.facts.model_dump(mode="json"), "observations": list(result.observations),
            "problems": [p.model_dump(mode="json") for p in result.problems],
            "instruction_evidence": [e.model_dump(mode="json") for e in result.instruction_evidence],
            "provider": result.provider, "model": result.model, "prompt_version": result.prompt_version, "calls": calls,
        }
        facts = [
            FactRow(
                workspace_id=row.workspace_id, application_id=row.id, run_id=run.id, key=r.key, value=r.value,
                status=r.status, reason=r.reason, evidence=[e.model_dump(mode="json") for e in r.evidence],
            ) for r in result.records
        ]
        db.add_all(facts)
        if corrections_in_use(db, row, run, facts):
            stored = reassess(db, row, run, facts, policy)
        else:
            stored = store_assessment(db, row, run, result.facts, result.assessment, result.note)
        db.execute(delete(ModelAnswer).where(ModelAnswer.application_id == row.id))
        record(
            db, row, "processing_completed", "system", run_id=str(run.id), assessment_id=str(stored.id),
            recommendation=stored.recommendation, model=result.model, prompt_version=result.prompt_version,
            fallback_reason=next((c["fallback_reason"] for c in calls if c["fallback_reason"]), None),
        )
        db.commit()


def _beat(claim: Claim, stop: threading.Event) -> None:
    while not stop.wait(HEARTBEAT):
        try:
            with open_session() as db:
                db.execute(update(Run).where(*_held(claim)).values(lease_expires_at=func.now() + LEASE))
                db.commit()
        except SQLAlchemyError:
            continue  # the lease outlasts two missed beats


def _attempt(claim: Claim) -> None:
    with open_session() as db:
        row = db.get(ApplicationRow, claim.application_id)
        rows = db.scalars(
            select(DocumentRow).where(DocumentRow.application_id == claim.application_id)
            .options(undefer(DocumentRow.content)).order_by(DocumentRow.created_at)
        ).all()
        if row is None:
            raise LeaseLost
        # The id stands in for the file name, so evidence points at one exact document.
        application, documents = to_domain(row), [Document(name=str(d.id), type=d.type, content=d.content) for d in rows]
    try:
        provider = get_provider(settings)
    except LLMError:
        raise RunFailed("model_not_configured", "The language model is not set up on this server.") from None
    llm = RecordedLLM(provider, claim)
    _save(claim, underwrite(application, documents, llm, load_policy()), llm.calls)


_current: Claim | None = None  # what this process is working on


def process_run(run_id: uuid.UUID) -> None:
    global _current
    while claim := _claim(run_id):
        _current = claim
        stop = threading.Event()
        beat = threading.Thread(target=_beat, args=(claim, stop), daemon=True)
        beat.start()
        try:
            return _attempt(claim)
        except LeaseLost:
            return
        except RunFailed as error:
            return _finish_failed(claim.run_id, claim.attempt, claim.application_id, error.code, error.message)
        except Exception as error:  # anything else may pass on another attempt
            log.error("run %s attempt %s: %s", claim.run_id, claim.attempt, where(error))
            with open_session() as db:
                db.execute(update(Run).where(*_held(claim)).values(status="queued"))
                db.commit()
        finally:
            _current = None
            stop.set()


def release() -> None:
    """Hands the current run back at shutdown, so that the next process need not wait for the lease to expire."""
    claim = _current
    if claim is None:
        return
    try:
        with open_session() as db:
            db.execute(update(Run).where(*_held(claim)).values(status="queued"))
            db.commit()
    except SQLAlchemyError as error:  # the lease expires instead
        log.error("could not release run %s: %s", claim.run_id, where(error))


# One worker, because the free model tier allows roughly one file a minute and MuPDF is not thread safe.
# shortcut: one file at a time per API process, add workers when the model quota allows more.
_queue: queue.Queue[uuid.UUID] = queue.Queue()
_waiting: set[uuid.UUID] = set()
_lock = threading.Lock()
_worker: threading.Thread | None = None


def _work() -> None:
    while True:
        run_id = _queue.get()
        try:
            process_run(run_id)
        except Exception as error:  # such as a lost database; the lease expires and the run is picked up again
            log.error("run %s: %s", run_id, where(error))
        finally:
            with _lock:
                _waiting.discard(run_id)


def submit(run_id: uuid.UUID) -> None:
    """Safe to call again and again: one process queues a run once, and the claim settles races between processes."""
    global _worker
    with _lock:
        if run_id in _waiting:
            return
        _waiting.add(run_id)
        _queue.put(run_id)
        if _worker is None:
            _worker = threading.Thread(target=_work, name="underwriting", daemon=True)
            _worker.start()


def resume_unfinished() -> bool:
    """Returns whether any run is still unfinished, including those another process holds."""
    with open_session() as db:
        runs = db.execute(select(Run.id, can_be_claimed()).where(Run.status.in_(("queued", "running"))).order_by(Run.created_at)).all()
    for run_id, claimable in runs:
        if claimable:
            submit(run_id)
    return bool(runs)


def recover(stop: threading.Event) -> None:
    """Runs at startup. After a quick restart the old process's lease is still valid, so this looks again until nothing is left."""
    while True:
        try:
            unfinished = resume_unfinished()
        except (SQLAlchemyError, ValueError) as error:
            log.error("could not resume unfinished runs: %s", where(error))
            unfinished = True
        if not unfinished or stop.wait(LEASE.total_seconds()):
            return
