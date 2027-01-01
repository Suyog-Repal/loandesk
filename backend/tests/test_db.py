from pathlib import Path

import pytest
from pydantic import SecretStr

from app import db
from app.config import Settings

SECRET = "pa55word"


def engine(url):
    return db.build_engine(SecretStr(url))


@pytest.mark.parametrize("url, sslmode", [
    (f"postgresql://u:{SECRET}@ep-x-pooler.neon.tech/app?sslmode=require&channel_binding=require", "require"),
    (f"postgres://u:{SECRET}@ep-x.neon.tech/app", "require"),
    (f"postgresql://u:{SECRET}@ep-x.neon.tech/app?sslmode=disable", "require"),
    (f"postgresql://u:{SECRET}@ep-x.neon.tech/app?sslmode=verify-full", "verify-full"),
    (f"postgresql://u:{SECRET}@localhost/app", None),
])
def test_remote_connections_are_always_encrypted(url, sslmode):
    made = engine(url)
    assert made.url.drivername == "postgresql+psycopg" and made.url.query.get("sslmode") == sslmode
    assert SECRET not in repr(made)


@pytest.mark.parametrize("url", [f"not a url {SECRET}", f"mysql://u:{SECRET}@h/app", f"sqlite:///{SECRET}"])
def test_a_wrong_url_is_refused_without_repeating_it(url):
    with pytest.raises(ValueError, match="DATABASE_URL") as error:
        engine(url)
    assert SECRET not in str(error.value) and error.value.__cause__ is None


def use(monkeypatch, url):
    monkeypatch.setattr(db, "settings", Settings(_env_file=None, database_url=url))
    db.get_engine.cache_clear()


def test_status_without_a_url(monkeypatch):
    use(monkeypatch, None)
    assert db.database_status() == "not_configured"


@pytest.mark.parametrize("url", [f"postgresql://u:{SECRET}@127.0.0.1:1/app", f"mysql://u:{SECRET}@h/app"])
def test_a_failed_connection_says_only_unavailable(monkeypatch, capfd, url):
    use(monkeypatch, url)
    assert db.database_status() == "unavailable"
    assert SECRET not in "".join(capfd.readouterr())
    db.get_engine.cache_clear()


def test_status_when_the_query_works(monkeypatch):
    class Connection:
        __enter__ = lambda self: self
        __exit__ = lambda self, *_: None
        execute = lambda self, statement: None
    use(monkeypatch, f"postgresql://u:{SECRET}@h/app")
    monkeypatch.setattr(db, "get_engine", lambda: type("E", (), {"connect": lambda self: Connection()})())
    assert db.database_status() == "ok"


def test_the_example_file_holds_placeholders_only():
    lines = (Path(__file__).parents[1] / ".env.example").read_text(encoding="utf-8").splitlines()
    values = dict(line.split("=", 1) for line in lines if "=" in line and line[0] != "#")
    assert not any(values[k] for k in ("DATABASE_URL", "GROQ_API_KEY", "GEMINI_API_KEY"))
