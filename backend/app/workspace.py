"""Finds the caller's workspace, from a signed-in session or a guest cookie. Routes only ever receive a Workspace."""

import hashlib
import secrets
import uuid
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
from app.tables import UsageCounter, UserSession, Workspace

COOKIE = "loandesk_workspace"
SESSION = "loandesk_session"
_cookie = APIKeyCookie(name=COOKIE, auto_error=False, description="Set by POST /api/session. HttpOnly. A signed-in browser uses loandesk_session instead.")


def database() -> Iterator[Session]:
    with open_session() as session:
        yield session


Db = Annotated[Session, Depends(database)]


def hashed(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def find_guest(db: Session, token: str | None) -> Workspace | None:
    if not token:
        return None
    oldest = datetime.now(UTC) - timedelta(days=settings.workspace_days)
    return db.scalar(select(Workspace).where(Workspace.token_hash == hashed(token), Workspace.last_seen_at >= oldest))


def signed_in(db: Session, request: Request) -> UserSession | None:
    """A session that has ended is an error, not a guest: the officer must not carry on in another workspace unawares."""
    token = request.cookies.get(SESSION)
    if not token:
        return None
    session = db.scalar(select(UserSession).where(UserSession.token_hash == hashed(token), UserSession.expires_at > datetime.now(UTC)))
    if session is None:
        raise ApiError(401, "signed_out", "Your sign-in has ended. Sign in again to continue.", clear_cookie=SESSION)
    return session


def workspace_of(db: Session, user_id: uuid.UUID) -> Workspace | None:
    return db.scalar(select(Workspace).where(Workspace.user_id == user_id))


def current_workspace(db: Db, request: Request, token: Annotated[str | None, Depends(_cookie)]) -> Workspace:
    session = signed_in(db, request)
    workspace = workspace_of(db, session.user_id) if session else find_guest(db, token)
    if workspace is None:
        raise ApiError(401, "no_session", "There is no workspace for this browser. Call POST /api/session first.")
    if datetime.now(UTC) - workspace.last_seen_at > timedelta(hours=1):
        workspace.last_seen_at = datetime.now(UTC)
        db.commit()
    return workspace


Owner = Annotated[Workspace, Depends(current_workspace)]


def resume_or_create_guest(db: Session, request: Request, response: Response) -> tuple[Workspace, bool]:
    token = request.cookies.get(COOKIE)
    workspace = find_guest(db, token)
    created = workspace is None
    now = datetime.now(UTC)
    if workspace is None:
        spend(db, client_scope("session", request), settings.daily_sessions_per_ip, "Too many new workspaces today from this address.")
        token = secrets.token_urlsafe(32)
        workspace = Workspace(token_hash=hashed(token))
        db.add(workspace)
        db.execute(delete(Workspace).where(Workspace.user_id.is_(None), Workspace.last_seen_at < now - timedelta(days=settings.workspace_days)))
        db.execute(delete(UsageCounter).where(UsageCounter.day < now.date() - timedelta(days=1)))
    else:
        workspace.last_seen_at = now
    db.commit()
    set_cookie(response, COOKIE, token, settings.workspace_days)
    return workspace, created


def set_cookie(response: Response, name: str, token: str, days: int) -> None:
    response.set_cookie(name, token, max_age=days * 86400, httponly=True, secure=settings.cookie_secure, samesite="lax")


def client_scope(purpose: str, request: Request) -> str:
    return f"{purpose}:ip:{hashed(request.client.host if request.client else 'unknown')}"


def spend(db: Session, scope: str, limit: int, message: str, amount: int = 1) -> None:
    """Counts a use today, or refuses. Counts live in the database so that a restart does not reset them."""
    statement = insert(UsageCounter).values(scope=scope, day=datetime.now(UTC).date(), count=amount)
    statement = statement.on_conflict_do_update(
        index_elements=["scope", "day"], set_={"count": UsageCounter.count + amount}, where=UsageCounter.count + amount <= limit,
    ).returning(UsageCounter.count)
    if db.scalar(statement) is None:
        raise ApiError(429, "limit_reached", message)
