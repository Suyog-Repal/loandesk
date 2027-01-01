"""Workspaces, applications, documents, and the protection around them."""

import hashlib
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from api_support import ALEMBIC, Browser, browser, postgres, refused, server, sql  # noqa: F401  fixtures
from alembic import command
from pydantic import SecretStr
from sqlalchemy.exc import IntegrityError
from test_dataset import PDFS
from test_documents import pdf

from app import db
from app.config import settings
from app.main import app
from app.workspace import COOKIE

SLIP, BANK = PDFS / "A01/salary-slip-2026-10.pdf", PDFS / "A01/bank-statement.pdf"
ROUTES = [(m.upper(), path) for path, item in app.openapi()["paths"].items() for m in item]


# Migrations

def test_migrations_match_the_models_and_can_be_undone(server):
    command.check(ALEMBIC)
    command.downgrade(ALEMBIC, "base")
    assert [r[0] for r in sql("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")] == ["alembic_version"]
    command.upgrade(ALEMBIC, "head")
    command.check(ALEMBIC)


@pytest.mark.parametrize("direct, host", [("postgresql://u@direct/x", "direct"), (None, "pooled")])
def test_migrations_prefer_the_direct_address(monkeypatch, direct, host):
    monkeypatch.setattr(settings, "database_url", SecretStr("postgresql://u@pooled/x"))
    monkeypatch.setattr(settings, "direct_database_url", direct and SecretStr(direct))
    assert db.migration_engine().url.host == host


# Workspaces

def test_the_session_cookie_is_protected_and_stored_as_a_hash(browser):
    browser.cookies.clear()
    response = browser.post("/api/session")
    header, token = response.headers["set-cookie"], browser.cookies[COOKIE]
    assert all(flag in header for flag in ("HttpOnly", "Secure", "SameSite=lax")) and token not in response.text
    stored = [r[0] for r in sql("SELECT token_hash FROM workspaces")]
    assert hashlib.sha256(token.encode()).hexdigest() in stored and token not in stored


def test_a_session_is_resumed(browser):
    app_id = browser.create()
    assert browser.post("/api/session").json()["created"] is False
    assert browser.view(app_id)["application"]["name"] == "Ananya Deshmukh"


def test_an_unused_workspace_expires_with_everything_in_it(browser):
    browser.filled()
    sql("UPDATE workspaces SET last_seen_at = now() - interval '31 days'")
    refused(browser.get("/api/applications"), 401, "no_session")
    assert browser.post("/api/session").json()["created"] is True
    assert browser.get("/api/applications").json()["items"] == []
    assert sql("SELECT count(*) FROM documents")[0][0] == 0


PUBLIC = {"/api/session", "/api/auth/nonce", "/api/auth/google", "/api/auth/logout", "/api/policy", "/api/health", "/api/health/live", "/api/samples"}
BODIES = {
    "PATCH": {"name": "Other"}, "facts": {"value": "1", "reason": "test"},
    "note": {"assessment_id": str(uuid.uuid4()), "text": "x"}, "decision": {"assessment_id": str(uuid.uuid4()), "outcome": "APPROVE"},
}


def call(client, method, path, app_id, doc_id):
    url = path.format(application_id=app_id, document_id=doc_id, key="bounce_count", sample_id="A01", page=1)
    if path.endswith("/documents"):
        return client.upload(app_id, SLIP)
    body = BODIES.get("PATCH" if method == "PATCH" else path.rsplit("/", 1)[-1] if "facts" not in path else "facts")
    return client.request(method, url, json=body) if body else client.request(method, url)


@pytest.mark.parametrize("method, path", [r for r in ROUTES if r[1] not in PUBLIC])
def test_no_route_reaches_another_workspace(browser, method, path):
    """Generated from the route list, so a new route is covered as soon as it exists."""
    app_id, view = browser.assessed()
    before = (view, browser.get(f"/api/applications/{app_id}/audit").json())
    stranger, doc_id = Browser(), view["documents"][0]["id"]
    if "{application_id}" in path or "{document_id}" in path:
        missing = call(stranger, method, path, uuid.uuid4(), uuid.uuid4())
        other = call(stranger, method, path, app_id, doc_id)
        refused(other, 404, "not_found")
        assert other.json() == missing.json()  # nothing reveals that the record exists
    elif method == "GET":
        assert stranger.get(path).json()["items"] == []
    stranger.cookies.clear()
    if path != "/api/applications" or method == "GET":
        refused(call(stranger, method, path, app_id, doc_id), 401, "no_session")
    assert (browser.view(app_id), browser.get(f"/api/applications/{app_id}/audit").json()) == before


def test_the_database_itself_refuses_links_across_workspaces(browser):
    other = Browser()
    app_id, mine = browser.assessed()
    other_id, theirs = other.assessed()
    stranger = sql("SELECT workspace_id FROM applications WHERE id = :i", i=other_id)[0][0]
    with pytest.raises(IntegrityError):
        sql("UPDATE documents SET workspace_id = :w WHERE application_id = :a", w=stranger, a=app_id)
    with pytest.raises(IntegrityError):  # an assessment from another application
        sql("""INSERT INTO decisions (id, workspace_id, application_id, assessment_id, outcome, final_note)
               SELECT gen_random_uuid(), workspace_id, id, :s, 'APPROVE', 'x' FROM applications WHERE id = :a""",
            s=theirs["assessment"]["id"], a=app_id)


def test_only_the_proxy_can_reach_the_api_when_a_secret_is_set(browser, monkeypatch):
    monkeypatch.setattr(settings, "proxy_secret", SecretStr("s3cret"))
    for headers in ({}, {"x-proxy-secret": ""}, {"x-proxy-secret": "wrong"}, {"x-proxy-secret": "\u00e9".encode()}):
        refused(browser.get("/api/applications", headers=headers), 403, "not_through_proxy")
    assert browser.get("/api/applications", headers={"x-proxy-secret": "s3cret"}).status_code == 200
    assert browser.get("/api/health/live").status_code == 200


def test_no_shared_cache_may_keep_a_response(browser):
    paths = ("/api/applications", "/api/policy", "/api/applications/nope")
    assert [browser.get(p).headers["cache-control"] for p in paths] == ["no-store"] * 3


@pytest.mark.parametrize("origin, allowed", [
    ("https://testserver", True), ("http://localhost:5173", True), (None, True), ("https://evil.example", False), ("null", False),
])
def test_changes_from_other_sites_are_refused(browser, origin, allowed):
    response = browser.post("/api/session", headers={"origin": origin} if origin else {})
    assert response.status_code == 200 if allowed else refused(response, 403, "wrong_origin")


# Applications

def test_a_sample_arrives_with_its_documents(browser):
    from test_dataset import APPLICANTS
    offered = browser.get("/api/samples").json()["items"]
    assert [s["id"] for s in offered] == list(APPLICANTS) and offered[0]["purpose"] == "Clean, comfortable case"
    app_id = browser.post("/api/applications/from-sample/A10").json()["id"]
    view = browser.view(app_id)
    assert (view["application"]["name"], view["application"]["status"]) == ("Aditya Bhosale", "draft")
    assert [d["type"] for d in view["documents"]] == ["bank_statement", *["salary_slip"] * 3]
    browser.process(app_id)
    item = browser.get("/api/applications").json()["items"][0]
    assert (item["recommendation"], item["foir_percent"], [r["rule_id"] for r in item["open_rules"]]) == ("REFER", "27.50", ["R4", "R8"])
    for unknown in ("H01", "A99", "..%2F..%2Fholdout"):  # hold-out cases are never offered
        refused(browser.post(f"/api/applications/from-sample/{unknown}"), 404, "not_found")


def test_the_list_shows_the_latest_assessment_only_while_it_fits(browser):
    app_id, _ = browser.assessed("A10")
    browser.correct(app_id, "bounce_count", "1")
    item = browser.get("/api/applications").json()["items"][0]
    assert [r["rule_id"] for r in item["open_rules"]] == ["R8"]
    browser.patch(f"/api/applications/{app_id}", json={"tenure_months": 24})
    item = browser.get("/api/applications").json()["items"][0]
    assert (item["recommendation"], item["foir_percent"], item["open_rules"]) == (None, None, [])


def test_recent_activity_covers_the_workspace_and_nothing_else(browser):
    Browser().create("A02")
    browser.create("A01"), browser.create("A04")
    items = browser.get("/api/activity").json()["items"]
    assert [(i["action"], i["applicant"]) for i in items] == [("application_created", "Sagar Pawar"), ("application_created", "Ananya Deshmukh")]
    assert len(browser.get("/api/activity", params={"limit": 1}).json()["items"]) == 1


def test_create_list_update_and_delete(browser):
    first, second = browser.create(), browser.create("A04")
    listed = browser.get("/api/applications").json()
    assert [i["id"] for i in listed["items"]] == [second, first] and listed["counts"] == {"draft": 2}
    assert browser.get("/api/applications", params={"status": "assessed"}).json()["items"] == []
    changed = browser.patch(f"/api/applications/{first}", json={"tenure_months": 36, "declared_emis": None}).json()
    assert (changed["tenure_months"], changed["declared_emis"], changed["requested_amount"]) == (36, None, "500000.00")
    assert browser.delete(f"/api/applications/{first}").status_code == 204
    refused(browser.get(f"/api/applications/{first}"), 404, "not_found")


@pytest.mark.parametrize("field, value", [
    ("name", "  "), ("name", "a\x00b"), ("name", "x" * 121), ("requested_amount", 1000.5), ("requested_amount", "-1"), ("requested_amount", "NaN"),
    ("tenure_months", 61), ("tenure_months", 11), ("tenure_months", "24"), ("date_of_birth", "2030-01-01"), ("declared_emis", ["0"]),
    ("declared_emis", ["1"] * 21), ("unknown", 1),
])
def test_invalid_details_are_refused(browser, field, value):
    from test_dataset import APPLICANTS
    good = {"application_date": "2027-01-04", **APPLICANTS["A01"]["application"]}
    message = refused(browser.post("/api/applications", json=good | {field: value}), 422, "invalid_request")
    assert field in message or field == "date_of_birth"
    app_id = browser.create()
    refused(browser.patch(f"/api/applications/{app_id}", json={field: value}), 422, "invalid_request")


def test_a_workspace_holds_a_limited_number_of_applications(browser, monkeypatch):
    monkeypatch.setattr(settings, "max_applications", 2)
    from test_dataset import APPLICANTS
    with ThreadPoolExecutor(4) as pool:  # together, not one after another
        codes = list(pool.map(lambda _: browser.post("/api/applications", json=APPLICANTS["A01"]["application"]).status_code, range(4)))
    assert sorted(codes) == [201, 201, 409, 409]


# Documents

def test_a_document_comes_back_as_it_was_sent(browser):
    app_id = browser.create()
    sent = browser.upload(app_id, SLIP).json()
    assert (sent["type"], sent["page_count"], sent["size"]) == ("salary_slip", 1, SLIP.stat().st_size)
    got = browser.get(f"/api/documents/{sent['id']}/file")
    assert got.content == SLIP.read_bytes() and got.headers["content-type"] == "application/pdf"
    assert got.headers["x-content-type-options"] == "nosniff" and "no-store" in got.headers["cache-control"]
    assert browser.delete(f"/api/documents/{sent['id']}").status_code == 204
    refused(browser.get(f"/api/documents/{sent['id']}/file"), 404, "not_found")


@pytest.mark.parametrize("content, status, code", [
    (b"", 422, "invalid_document"), (b"GIF89a", 422, "invalid_document"), (b"%PDF-1.7 broken", 422, "invalid_document"),
    (pdf(""), 422, "invalid_document"), (pdf(*["x"] * 21), 422, "invalid_document"),
    (b"%PDF-" + b"0" * (5 * 1024 * 1024), 413, "too_large"), (b"%PDF-" + b"0" * (8 * 1024 * 1024), 413, "too_large"),
])
def test_unusable_files_are_refused(browser, content, status, code):
    app_id = browser.create()
    refused(browser.upload(app_id, SLIP, content=content), status, code)
    assert browser.view(app_id)["documents"] == []


def test_uploads_are_limited_by_size_per_address_and_in_all(browser, monkeypatch):
    app_id, kb = browser.create(), -(-SLIP.stat().st_size // 1024)
    monkeypatch.setattr(settings, "max_stored_mb", 0)
    refused(browser.upload(app_id, SLIP), 503, "storage_full")
    monkeypatch.setattr(settings, "max_stored_mb", 300)
    monkeypatch.setattr(settings, "daily_upload_mb_per_ip", 1)
    sql("delete from usage_counters")
    assert browser.upload(app_id, SLIP).status_code == 201
    assert sql("select count from usage_counters where scope like 'upload-kb:%'")[0][0] == kb
    sql("update usage_counters set count = :n where scope like 'upload-kb:%'", n=1024 - 1)
    other = Browser()  # a new workspace does not help
    refused(other.upload(other.create(), BANK), 429, "limit_reached")


def test_upload_rules(browser, monkeypatch):
    app_id = browser.create()
    refused(browser.upload(app_id, SLIP, synthetic_confirmed="false"), 422, "confirmation_required")
    refused(browser.upload(app_id, SLIP, type="passport"), 422, "invalid_request")
    assert browser.upload(app_id, SLIP).status_code == 201
    refused(browser.upload(app_id, SLIP), 409, "duplicate_document")
    assert browser.upload(app_id, BANK).status_code == 201
    refused(browser.upload(app_id, PDFS / "A02/bank-statement.pdf"), 409, "statement_exists")
    monkeypatch.setattr(settings, "max_documents", 2)
    refused(browser.upload(app_id, PDFS / "A01/salary-slip-2026-11.pdf"), 409, "too_many_documents")


@pytest.mark.parametrize("sent, kept", [("../../etc/passwd.pdf", "passwd.pdf"), ("C:\\x\\slip.pdf", "slip.pdf"), ("a;b.pdf", "a;b.pdf"), ("वेतन.pdf", "वेतन.pdf")])
def test_file_names_are_made_safe(browser, sent, kept):
    response = browser.post(
        f"/api/applications/{browser.create()}/documents", data={"type": "salary_slip", "synthetic_confirmed": "true"},
        files={"file": (sent, SLIP.read_bytes())}).json()
    assert response["filename"] == kept
    header = browser.get(f"/api/documents/{response['id']}/file").headers["content-disposition"]
    assert '"' not in header and header.isascii()


# Errors and documentation

def test_a_lost_database_gives_a_plain_error(browser, monkeypatch, caplog):
    monkeypatch.setattr(settings, "database_url", SecretStr("postgresql://someone:pa55word@127.0.0.1:1/x"))
    db.get_engine.cache_clear()
    response = browser.get("/api/applications")
    db.get_engine.cache_clear()
    refused(response, 503, "database_unavailable")
    assert not any(secret in response.text + caplog.text for secret in ("someone", "pa55word", "127.0.0.1"))


def test_openapi_documents_every_route():
    document = app.openapi()
    for path, item in document["paths"].items():
        for operation in item.values():
            assert operation["summary"] and operation["tags"]
            if path not in PUBLIC:
                assert operation["security"] and "4XX" in operation["responses"]
    assert "synthetic" in document["info"]["description"]


def test_a_page_is_served_as_an_image_at_two_pixels_a_point(browser):
    import pymupdf
    app_id, view = browser.assessed()
    statement = next(d for d in view["documents"] if d["type"] == "bank_statement")
    response = browser.get(f"/api/documents/{statement['id']}/pages/1")
    image, page = pymupdf.Pixmap(response.content), pymupdf.open(PDFS / "A01/bank-statement.pdf")[0]
    assert response.headers["content-type"] == "image/png"
    assert (image.width, image.height) == (round(page.rect.width * 2), round(page.rect.height * 2))
    refused(browser.get(f"/api/documents/{statement['id']}/pages/{statement['page_count'] + 1}"), 404, "not_found")
    refused(browser.get(f"/api/documents/{statement['id']}/pages/0"), 422, "invalid_request")


def test_policy_is_served_with_its_notice(browser):
    body = browser.get("/api/policy").json()
    assert body["version"] == "demo-1.0" and "Synthetic" in body["notice"]
