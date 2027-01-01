"""A migrated throwaway database, a client per browser, and processing that runs when the test says so."""

import pytest
from alembic import command
from alembic.config import Config
from fakes import FakeLLM
from fastapi.testclient import TestClient
from postgres import temporary_postgres
from pydantic import SecretStr
from sqlalchemy import text
from test_dataset import APPLICANTS, PDFS

from app import db, processing
from app.config import settings
from app.main import app

ALEMBIC = Config(str(PDFS.parents[2] / "backend" / "alembic.ini"))


@pytest.fixture(scope="session")
def postgres():
    with temporary_postgres() as url:
        if url is None:
            pytest.skip("Postgres is not available. Install requirements-dev.txt or set TEST_DATABASE_URL.")
        settings.database_url = SecretStr(url)
        db.get_engine.cache_clear()
        command.upgrade(ALEMBIC, "head")
        yield url
        db.get_engine().dispose()
        settings.database_url = None
        db.get_engine.cache_clear()


class Browser(TestClient):
    """One visitor with their own cookie."""

    def __init__(self):
        super().__init__(app, base_url="https://testserver", raise_server_exceptions=False)
        assert self.post("/api/session").status_code == 200

    def create(self, case="A01", **changes):
        response = self.post("/api/applications", json={"application_date": "2027-01-04", **APPLICANTS[case]["application"], **changes})
        assert response.status_code == 201, response.text
        return response.json()["id"]

    def upload(self, app_id, path, type=None, content=None, **form):
        type = type or ("salary_slip" if path.name.startswith("salary") else "bank_statement")
        return self.post(
            f"/api/applications/{app_id}/documents", data={"type": type, "synthetic_confirmed": "true", **form},
            files={"file": (path.name, path.read_bytes() if content is None else content, "application/pdf")})

    def filled(self, case="A01", **changes):
        app_id = self.create(case, **changes)
        for path in sorted((PDFS / case).iterdir()):
            assert self.upload(app_id, path).status_code == 201
        return app_id

    def process(self, app_id, run=True):
        response = self.post(f"/api/applications/{app_id}/process")
        assert response.status_code == 202, response.text
        if run:
            import uuid
            processing.process_run(uuid.UUID(response.json()["id"]))
        return response.json()

    def view(self, app_id):
        response = self.get(f"/api/applications/{app_id}")
        assert response.status_code == 200, response.text
        return response.json()

    def assessed(self, case="A01", **changes):
        app_id = self.filled(case, **changes)
        self.process(app_id)
        return app_id, self.view(app_id)

    def correct(self, app_id, key, value=None, reason="Checked with the applicant"):
        return self.put(f"/api/applications/{app_id}/facts/{key}", json={"value": value, "reason": reason})

    def decide(self, app_id, assessment_id, outcome, **more):
        return self.post(f"/api/applications/{app_id}/decision", json={"assessment_id": assessment_id, "outcome": outcome, **more})


class Server:
    def __init__(self):
        self.llm, self.submitted = FakeLLM(), []


@pytest.fixture
def server(postgres, monkeypatch):
    """Set server.llm to change the model. Queued runs are only noted, in server.submitted."""
    server = Server()
    monkeypatch.setattr(processing, "get_provider", lambda _: server.llm)
    monkeypatch.setattr(processing, "submit", server.submitted.append)
    sql("TRUNCATE workspaces, usage_counters CASCADE")
    return server


@pytest.fixture
def browser(server):
    return Browser()


def sql(statement, **values):
    with db.get_engine().begin() as connection:
        result = connection.execute(text(statement), values)
        return result.all() if result.returns_rows else result.rowcount


def refused(response, status, code):
    assert (response.status_code, response.json()["error"]["code"]) == (status, code), response.text
    return response.json()["error"]["message"]
