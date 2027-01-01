"""Database connection for Neon or local Postgres. Tables arrive with the persistence phase.

Check the connection, from backend: .venv/Scripts/python -m app.db
"""

from functools import lru_cache

from pydantic import SecretStr
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase

from app.config import settings


class Base(DeclarativeBase):
    """Parent of every table. Alembic compares its metadata with the database."""


def build_engine(database_url: SecretStr) -> Engine:
    try:
        url = make_url(database_url.get_secret_value())
    except ArgumentError:
        raise ValueError("DATABASE_URL is not a valid database URL") from None  # the original error can quote the URL
    if url.drivername not in ("postgres", "postgresql", "postgresql+psycopg"):
        raise ValueError("DATABASE_URL must be a PostgreSQL URL")
    url = url.set(drivername="postgresql+psycopg")
    encrypted = url.query.get("sslmode") in ("require", "verify-ca", "verify-full")
    if url.host not in ("localhost", "127.0.0.1", "db") and not encrypted:  # db is the Docker Compose service
        url = url.update_query_dict({"sslmode": "require"})
    return create_engine(
        url,
        pool_size=5, max_overflow=5, pool_timeout=10,
        # Neon suspends when idle and drops connections, so test each one before use and renew it early.
        pool_pre_ping=True, pool_recycle=300,
        # Neon's pooled address shares server connections, which breaks server-side prepared statements.
        connect_args={"connect_timeout": 10, "prepare_threshold": None},
        hide_parameters=True,  # keeps applicant data out of error messages
    )


@lru_cache
def get_engine() -> Engine:
    if settings.database_url is None:
        raise ValueError("DATABASE_URL is not set")
    return build_engine(settings.database_url)


def database_status() -> str:
    """One word only. The driver's own errors name the host and user."""
    if settings.database_url is None:
        return "not_configured"
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except (SQLAlchemyError, ValueError):
        return "unavailable"
    return "ok"


if __name__ == "__main__":
    status = database_status()
    print(f"database: {status}")
    raise SystemExit(status != "ok")
