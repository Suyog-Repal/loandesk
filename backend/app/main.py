import secrets
import threading
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from starlette.exceptions import HTTPException

from app import api, errors, processing
from app.config import settings
from app.db import database_status
from app.documents import MAX_BYTES

MAX_BODY = MAX_BYTES + 64 * 1024  # a full-size PDF and the form around it


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop = threading.Event()
    if settings.database_url:
        threading.Thread(target=processing.recover, args=(stop,), name="recovery", daemon=True).start()
    yield
    stop.set()
    processing.release()


class LimitBody:
    """Stops reading an oversized request while it arrives, whatever its headers claim."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        size = 0

        async def limited():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > MAX_BODY:
                raise HTTPException(413, "The file is larger than 5 MB.")
            return message

        await self.app(scope, limited if scope["type"] == "http" else receive, send)


app = FastAPI(
    title="LoanDesk API",
    version="0.4.0",
    lifespan=lifespan,
    description=(
        "Reads synthetic salary slips and bank statements, applies a synthetic lending policy and drafts a decision note. "
        "A credit officer makes the decision.\n\n"
        "**Demonstration only. Upload synthetic documents, never real ones.**\n\n"
        "Call `POST /api/session` first. It sets a cookie that identifies a guest workspace, and every other route works within it. "
        "Signing in with Google gives an account with its own workspace instead. "
        'Errors have one shape: `{"error": {"code", "message"}}`. Amounts are text, such as `"25000.00"`.'
    ),
)
errors.install(app)
app.include_router(api.router)
app.add_middleware(LimitBody)


HEALTH = ("/api/health", "/api/health/live")


@app.middleware("http")
async def only_through_the_proxy(request: Request, call_next):
    secret = settings.proxy_secret
    if secret and request.url.path.startswith("/api/") and request.url.path not in HEALTH:
        sent = request.headers.get("x-proxy-secret", "")
        if not secrets.compare_digest(sent.encode(), secret.get_secret_value().encode()):
            return errors.error_response(403, "not_through_proxy", "Open LoanDesk at its web address. The API does not take direct requests.")
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Cache-Control", "no-store")  # the proxy's cache must never keep one visitor's data
    return response


@app.middleware("http")
async def same_origin(request: Request, call_next):
    """A page on another site must not change data with this browser's cookie."""
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin is not None:
        if origin not in settings.allowed_origins and urlsplit(origin).netloc != request.headers.get("host"):
            return errors.error_response(403, "wrong_origin", "Requests from this site are not allowed.")
    return await call_next(request)


@app.get("/api/health/live", tags=["Reference"], summary="Whether the API is running")
def live() -> dict[str, str]:
    """For the host's check every few seconds. It leaves the database alone, so that Neon can sleep."""
    return {"status": "ok"}


@app.get("/api/health", tags=["Reference"], summary="API and database status")
def health() -> dict[str, str]:
    return {"status": "ok", "database": database_status(), "llm_provider": settings.llm_provider}
