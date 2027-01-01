import subprocess
import sys

from fastapi.testclient import TestClient

from app import main


def test_health(monkeypatch):
    monkeypatch.setattr(main, "database_status", lambda: "unavailable")  # tests never touch the real database
    response = TestClient(main.app).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "unavailable", "llm_provider": main.settings.llm_provider}


def test_the_hosts_check_does_not_touch_the_database(monkeypatch):
    monkeypatch.setattr(main, "database_status", lambda: 1 / 0)
    assert TestClient(main.app).get("/api/health/live").json() == {"status": "ok"}


def test_underwriting_does_not_load_web_or_database_code():
    code = (
        "import sys, app.underwriting.policy, app.underwriting.facts;"
        "bad = {'fastapi', 'sqlalchemy', 'httpx', 'app.config', 'app.main'} & set(sys.modules);"
        "sys.exit(str(bad) if bad else 0)"
    )
    subprocess.run([sys.executable, "-c", code], check=True)
