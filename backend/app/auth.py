"""Google sign-in. Google says who the person is; the session and everything after it are LoanDesk's own."""

import logging
import secrets
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import httpx
from fastapi import Request, Response
from google.auth.exceptions import GoogleAuthError, TransportError
from google.oauth2 import id_token
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import settings
from app.errors import ApiError, where
from app.review import record
from app.tables import ApplicationRow, User, UserSession, Workspace
from app.workspace import COOKIE, SESSION, client_scope, find_guest, hashed, set_cookie, spend, workspace_of

NONCE = "loandesk_sign_in"
log = logging.getLogger("loandesk")


def fetch(url: str, method: str = "GET", body=None, headers=None, timeout=10, **_) -> SimpleNamespace:
    """Lets Google's library fetch its public keys with the HTTP client we already have."""
    try:
        reply = httpx.request(method, url, content=body, headers=headers, timeout=timeout)
    except httpx.HTTPError as error:
        raise TransportError(type(error).__name__) from None
    return SimpleNamespace(status=reply.status_code, headers=reply.headers, data=reply.content)


def nonce_for(request: Request, response: Response) -> str:
    """The cookie holds a secret and Google signs its hash, so a stolen or planted ID token is useless in another browser."""
    secret = request.cookies.get(NONCE) or secrets.token_urlsafe(32)  # two open tabs share one
    set_cookie(response, NONCE, secret, days=1)
    return hashed(secret)


def verified(credential: str, secret: str | None) -> dict:
    """Checks signature, audience, issuer and expiry with Google's library, then the nonce."""
    if not settings.google_client_id:
        raise ApiError(404, "sign_in_off", "Google sign-in is not set up on this server.")
    refused = ApiError(401, "sign_in_failed", "Google sign-in could not be confirmed. Reload the page and try again.")
    if not secret:
        raise refused
    try:
        person = id_token.verify_oauth2_token(credential, fetch, settings.google_client_id, clock_skew_in_seconds=10)
    except TransportError:
        raise ApiError(503, "google_unavailable", "Google could not be reached to confirm the sign-in. Try again shortly.") from None
    except (ValueError, KeyError, TypeError, AttributeError, GoogleAuthError) as error:  # malformed tokens fail in many ways
        log.warning("sign-in refused: %s", where(error))
        raise refused from None
    if not secrets.compare_digest(str(person.get("nonce", "")).encode(), hashed(secret).encode()) or not person.get("sub"):
        raise refused
    return person


def sign_in(db: Session, request: Request, response: Response, credential: str, bring_guest_work: bool) -> None:
    spend(db, client_scope("sign-in", request), settings.daily_sign_ins_per_ip, "Too many sign-ins today from this address.")
    db.commit()  # failed attempts count too
    person, now = verified(credential, request.cookies.get(NONCE)), datetime.now(UTC)
    email = person.get("email", "")
    about = {"email": email, "name": person.get("name") or email or "Google user", "last_sign_in_at": now}
    # Also locks the user, so that two first sign-ins at once take turns.
    user_id = db.scalar(
        insert(User).values(google_sub=person["sub"], **about).on_conflict_do_update(index_elements=["google_sub"], set_=about).returning(User.id))
    own = workspace_of(db, user_id)
    guest = find_guest(db, request.cookies.get(COOKIE)) if bring_guest_work else None
    if guest:
        own = _take_over(db, guest, own, user_id)
    elif own is None:
        db.add(Workspace(user_id=user_id))
    # A new token every time. One that was in the browser before sign-in never becomes valid.
    token = secrets.token_urlsafe(32)
    db.execute(delete(UserSession).where((UserSession.expires_at < now) | (UserSession.token_hash == hashed(request.cookies.get(SESSION, "")))))
    db.add(UserSession(user_id=user_id, token_hash=hashed(token), expires_at=now + timedelta(days=settings.sign_in_days)))
    db.commit()
    set_cookie(response, SESSION, token, settings.sign_in_days)
    response.delete_cookie(NONCE)
    if guest:
        response.delete_cookie(COOKIE)


def _take_over(db: Session, guest: Workspace, own: Workspace | None, user_id) -> Workspace:
    """Moves guest work into the account, all or nothing. The guest cookie stops working."""
    guest = db.scalar(
        select(Workspace).where(Workspace.id == guest.id, Workspace.user_id.is_(None)).with_for_update().execution_options(populate_existing=True))
    if guest is None:
        raise ApiError(409, "already_moved", "The work in this browser has just been moved into an account. Reload the page.")
    moving = db.scalars(select(ApplicationRow.id).where(ApplicationRow.workspace_id == guest.id)).all()
    if own is None:  # a new account simply takes the workspace
        guest.user_id, guest.token_hash, own = user_id, None, guest
    else:
        db.get(Workspace, own.id, with_for_update=True)
        kept = db.scalar(select(func.count()).select_from(ApplicationRow).where(ApplicationRow.workspace_id == own.id))
        if moving and kept + len(moving) > settings.max_applications:
            raise ApiError(409, "too_many_applications", (
                f"Your account has {kept} applications and this browser has {len(moving)}. An account holds up to {settings.max_applications}. "
                "Sign in without them, or delete some first."))
        # The foreign keys carry the change to every document, fact, decision and event.
        db.execute(update(ApplicationRow).where(ApplicationRow.workspace_id == guest.id).values(workspace_id=own.id))
        db.delete(guest)
    db.flush()
    for row in db.scalars(select(ApplicationRow).where(ApplicationRow.id.in_(moving)).execution_options(populate_existing=True)):
        record(db, row, "moved_to_account")
    return own


def sign_out(db: Session, request: Request, response: Response) -> None:
    if token := request.cookies.get(SESSION):
        db.execute(delete(UserSession).where(UserSession.token_hash == hashed(token)))
        db.commit()
    response.delete_cookie(SESSION)
