"""Anonymous ownership. Routes only ever receive a Workspace, so sign-in can later change how one is found."""

import hashlib
import secrets
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, Request, Response
from fastapi.security import APIKeyCookie
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import settings
from app.db import open_session
from app.errors import ApiError
from app.tables import UsageCounter, Workspace

COOKIE = "loandesk_workspace"
_cookie = APIKeyCookie(name=COOKIE, auto_error=False, description="Set by POST /api/session. HttpOnly.")


def database() -> Iterator[Session]:
    with open_session() as session:
        yield session


Db = Annotated[Session, Depends(database)]


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _find(db: Session, token: str | None) -> Workspace | None:
    if not token:
        return None
    oldest = datetime.now(UTC) - timedelta(days=settings.workspace_days)
    return db.scalar(select(Workspace).where(Workspace.token_hash == _hash(token), Workspace.last_seen_at >= oldest))


def current_workspace(db: Db, token: Annotated[str | None, Depends(_cookie)]) -> Workspace:
    workspace = _find(db, token)
    if workspace is None:
        raise ApiError(401, "no_session", "There is no workspace for this browser. Call POST /api/session first.")
    if datetime.now(UTC) - workspace.last_seen_at > timedelta(hours=1):
        workspace.last_seen_at = datetime.now(UTC)
        db.commit()
    return workspace


Owner = Annotated[Workspace, Depends(current_workspace)]


def resume_or_create(db: Session, request: Request, response: Response) -> tuple[Workspace, bool]:
    token = request.cookies.get(COOKIE)
    workspace = _find(db, token)
    created = workspace is None
    now = datetime.now(UTC)
    if workspace is None:
        spend(db, client_scope("session", request), settings.daily_sessions_per_ip, "Too many new workspaces today from this address.")
        token = secrets.token_urlsafe(32)
        workspace = Workspace(token_hash=_hash(token))
        db.add(workspace)
        db.execute(delete(Workspace).where(Workspace.last_seen_at < now - timedelta(days=settings.workspace_days)))
        db.execute(delete(UsageCounter).where(UsageCounter.day < now.date() - timedelta(days=1)))
    else:
        workspace.last_seen_at = now
    db.commit()
    response.set_cookie(
        COOKIE, token, max_age=settings.workspace_days * 86400, httponly=True, secure=settings.cookie_secure, samesite="lax",
    )
    return workspace, created


def client_scope(purpose: str, request: Request) -> str:
    return f"{purpose}:ip:{_hash(request.client.host if request.client else 'unknown')}"


def spend(db: Session, scope: str, limit: int, message: str) -> None:
    """Counts one use today, or refuses. Counts live in the database so that a restart does not reset them."""
    statement = insert(UsageCounter).values(scope=scope, day=datetime.now(UTC).date(), count=1)
    statement = statement.on_conflict_do_update(
        index_elements=["scope", "day"], set_={"count": UsageCounter.count + 1}, where=UsageCounter.count < limit,
    ).returning(UsageCounter.count)
    if db.scalar(statement) is None:
        raise ApiError(429, "limit_reached", message)
