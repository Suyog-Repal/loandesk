import subprocess
import sys

from fastapi.testclient import TestClient

from app.main import app


def test_health():
    response = TestClient(app).get("/api/health")
    assert response.status_code == 200 and response.json()["status"] == "ok"


def test_underwriting_does_not_load_web_or_database_code():
    code = (
        "import sys, app.underwriting.policy, app.underwriting.facts;"
        "bad = {'fastapi', 'sqlalchemy', 'httpx', 'app.config', 'app.main'} & set(sys.modules);"
        "sys.exit(str(bad) if bad else 0)"
    )
    subprocess.run([sys.executable, "-c", code], check=True)
