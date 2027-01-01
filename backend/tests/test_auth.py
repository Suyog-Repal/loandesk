"""Google sign-in, sessions, and moving guest work into an account."""

import hashlib
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from alembic import command
from api_support import ALEMBIC, Browser, browser, postgres, refused, server, sql  # noqa: F401  fixtures
from fake_google import CLIENT, certificates, token
from fakes import FakeLLM
from google.auth.exceptions import TransportError
from sqlalchemy.exc import IntegrityError

from app import auth, processing
from app.auth import NONCE
from app.config import settings
from app.workspace import COOKIE, SESSION


@pytest.fixture(autouse=True)
def google(server, monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", CLIENT)
    monkeypatch.setattr(auth, "fetch", certificates)
    sql("TRUNCATE users CASCADE")


def sign_in(browser, sub="1001", bring=False, **claims):
    claims = {"nonce": browser.post("/api/auth/nonce").json()["nonce"], "sub": sub, **claims}
    return browser.post("/api/auth/google", json={"credential": token(**claims), "bring_guest_work": bring})


def account(browser):
    return browser.post("/api/session").json()


def names(browser):
    return sorted(a["id"] for a in browser.get("/api/applications").json()["items"])


def signed_in(sub="1001"):
    visitor = Browser()
    assert sign_in(visitor, sub).status_code == 204
    return visitor


# The ID token

def test_signing_in_creates_an_account_with_its_own_workspace(browser):
    assert account(browser)["user"] is None and account(browser)["google_client_id"] == CLIENT
    assert sign_in(browser).status_code == 204
    me = account(browser)
    assert (me["user"]["name"], me["user"]["email"], me["applications"]) == ("Officer 1001", "officer1001@example.com", 0)
    assert "1001" not in str({k: v for k, v in me["user"].items() if k not in ("name", "email")})  # Google's id stays inside


@pytest.mark.parametrize("claims", [
    {"signed_by": "someone else"}, {"aud": "another-app.apps.googleusercontent.com"}, {"iss": "https://evil.example"}, {"iss": None},
    {"iat": 1_700_000_000, "exp": 1_700_003_600}, {"iat": int(time.time()) + 3600, "exp": int(time.time()) + 7200},
    {"nonce": "wrong"}, {"nonce": None}, {"sub": None}, {"sub": ""},
])
def test_a_token_that_fails_any_check_is_refused(browser, claims):
    refused(sign_in(browser, **claims), 401, "sign_in_failed")
    assert SESSION not in browser.cookies and sql("SELECT count(*) FROM users")[0][0] == 0
    assert sign_in(browser).status_code == 204  # the same token without the fault is accepted


@pytest.mark.parametrize("credential", ["x", "a.b.c", "e30.e30.e30", "bnVsbA.bnVsbA.bnVsbA", "é.é.é", "." * 50])
def test_malformed_tokens_are_refused(browser, credential):
    browser.post("/api/auth/nonce")
    response = browser.post("/api/auth/google", json={"credential": credential})
    refused(response, 401, "sign_in_failed")


def test_an_unsigned_token_is_refused(browser):
    nonce = browser.post("/api/auth/nonce").json()["nonce"]
    _, body, signature = token(nonce).split(".")
    for head in ("eyJhbGciOiJub25lIn0", "eyJhbGciOiJub25lIiwia2lkIjoiazEifQ"):  # {"alg":"none"}
        for end in ("", signature):
            refused(browser.post("/api/auth/google", json={"credential": f"{head}.{body}.{end}"}), 401, "sign_in_failed")


def test_a_token_works_only_in_the_browser_that_asked_for_it(browser):
    """Neither a stolen token nor one planted to sign the victim in to the attacker's account."""
    nonce = browser.post("/api/auth/nonce").json()["nonce"]
    other = Browser()
    for prepared in (False, True):
        if prepared:
            other.post("/api/auth/nonce")
        refused(other.post("/api/auth/google", json={"credential": token(nonce)}), 401, "sign_in_failed")
    used = {"credential": token(nonce)}
    assert browser.post("/api/auth/google", json=used).status_code == 204
    refused(browser.post("/api/auth/google", json=used), 401, "sign_in_failed")  # once only


def test_the_nonce_does_not_reveal_its_cookie(browser):
    response = browser.post("/api/auth/nonce")
    header, secret = response.headers["set-cookie"], browser.cookies[NONCE]
    assert all(flag in header for flag in ("HttpOnly", "Secure", "SameSite=lax")) and secret not in response.text
    assert browser.post("/api/auth/nonce").json() == response.json()  # a second tab does not break the first


def test_sign_in_from_another_site_is_refused(browser):
    for path in ("nonce", "google", "logout"):
        refused(browser.post(f"/api/auth/{path}", json={"credential": "x"}, headers={"origin": "https://evil.example"}), 403, "wrong_origin")


def test_when_google_cannot_be_reached_or_is_not_set_up(browser, monkeypatch):
    def down(*_, **__):
        raise TransportError("ConnectError")
    monkeypatch.setattr(auth, "fetch", down)
    refused(sign_in(browser), 503, "google_unavailable")
    monkeypatch.setattr(settings, "google_client_id", None)
    refused(sign_in(browser), 404, "sign_in_off")
    assert account(browser)["google_client_id"] is None


def test_sign_in_attempts_are_limited(browser, monkeypatch):
    monkeypatch.setattr(settings, "daily_sign_ins_per_ip", 2)
    for _ in range(2):  # failures count
        refused(sign_in(browser, nonce=None), 401, "sign_in_failed")
    refused(sign_in(browser), 429, "limit_reached")


# Sessions

def test_the_session_cookie_is_protected_new_each_time_and_stored_as_a_hash(browser):
    browser.cookies.set(SESSION, "planted-by-an-attacker", domain="testserver.local")
    response = sign_in(browser)
    header = next(h for h in response.headers.get_list("set-cookie") if h.startswith(SESSION))
    value = header.split("=", 1)[1].split(";")[0]
    assert all(flag in header for flag in ("HttpOnly", "Secure", "SameSite=lax")) and value != "planted-by-an-attacker" and len(value) >= 43
    assert sql("SELECT token_hash FROM user_sessions")[0][0] == hashlib.sha256(value.encode()).hexdigest()


def test_signing_out_ends_the_session_even_for_a_copied_cookie(browser):
    sign_in(browser)
    thief = Browser()
    thief.cookies.set(SESSION, browser.cookies[SESSION])
    assert account(thief)["user"]
    assert browser.post("/api/auth/logout").status_code == 204 and SESSION not in browser.cookies
    refused(thief.get("/api/applications"), 401, "signed_out")
    assert account(browser)["user"] is None and browser.post("/api/auth/logout").status_code == 204


def test_signing_out_leaves_other_browsers_signed_in():
    one, two = signed_in(), signed_in()
    one.post("/api/auth/logout")
    assert account(two)["user"]


def test_an_ended_session_says_so_and_never_becomes_a_guest_unnoticed(browser):
    sign_in(browser)
    browser.create()
    sql("UPDATE user_sessions SET expires_at = now() - interval '1 second'")
    refused(browser.get("/api/applications"), 401, "signed_out")
    assert SESSION not in browser.cookies  # cleared, so the next visit can start afresh
    assert account(browser)["user"] is None and names(browser) == []


def test_signing_in_again_replaces_this_browsers_session(browser):
    sign_in(browser)
    old = browser.cookies[SESSION]
    sign_in(browser, "2002")
    assert account(browser)["user"]["email"] == "officer2002@example.com"
    thief = Browser()
    thief.cookies.set(SESSION, old)
    refused(thief.get("/api/applications"), 401, "signed_out")


# Accounts and isolation

def test_work_is_there_from_any_browser_and_never_expires(browser):
    sign_in(browser)
    app_id, view = browser.assessed()
    sql("UPDATE workspaces SET last_seen_at = now() - interval '400 days'")
    Browser()  # a new guest triggers the clean-up
    other = signed_in()
    assert names(other) == [app_id] and other.view(app_id) == view
    assert other.get(f"/api/applications/{app_id}/audit").json() == browser.get(f"/api/applications/{app_id}/audit").json()


def test_the_account_follows_googles_id_not_the_email(browser):
    sign_in(browser)
    app_id = browser.create()
    renamed, impostor = Browser(), Browser()
    sign_in(renamed, "1001", email="new@example.com", name="New Name")
    assert names(renamed) == [app_id] and account(renamed)["user"]["name"] == "New Name"
    sign_in(impostor, "9999", email="officer1001@example.com")  # the address now belongs to someone else
    assert names(impostor) == []


def test_two_users_and_a_guest_cannot_reach_each_other(browser):
    """Every route is checked against strangers in test_api. This adds accounts on both sides."""
    one, two = signed_in("1"), signed_in("2")
    owned = {visitor: visitor.assessed() for visitor in (one, two, browser)}
    for visitor in owned:
        assert names(visitor) == [owned[visitor][0]]
        for other, (app_id, view) in owned.items():
            if other is visitor:
                continue
            document = view["documents"][0]["id"]
            for method, path, body in (
                ("GET", f"applications/{app_id}", None), ("GET", f"applications/{app_id}/audit", None), ("PATCH", f"applications/{app_id}", {"name": "x"}),
                ("POST", f"applications/{app_id}/process", None), ("DELETE", f"applications/{app_id}", None), ("GET", f"documents/{document}/file", None),
                ("GET", f"documents/{document}/pages/1", None), ("DELETE", f"documents/{document}", None),
                ("PUT", f"applications/{app_id}/facts/bounce_count", {"value": "0", "reason": "test"}),
                ("PUT", f"applications/{app_id}/note", {"assessment_id": view["assessment"]["id"], "text": "x"}),
                ("POST", f"applications/{app_id}/decision", {"assessment_id": view["assessment"]["id"], "outcome": "APPROVE"}),
            ):
                refused(visitor.request(method, f"/api/{path}", json=body), 404, "not_found")
            assert app_id not in visitor.get("/api/activity").text


def test_two_first_sign_ins_at_once_make_one_account():
    visitors = [Browser() for _ in range(4)]
    with ThreadPoolExecutor(4) as pool:
        assert {r.status_code for r in pool.map(sign_in, visitors)} == {204}
    assert sql("SELECT (SELECT count(*) FROM users), (SELECT count(*) FROM workspaces WHERE user_id IS NOT NULL)")[0] == (1, 1)


def test_a_workspace_has_exactly_one_kind_of_owner(browser):
    sign_in(browser)
    for change in ("token_hash = 'x' WHERE user_id IS NOT NULL", "user_id = NULL WHERE user_id IS NOT NULL"):
        with pytest.raises(IntegrityError):
            sql(f"UPDATE workspaces SET {change}")


# Guest work

def everything(browser, app_id):
    return browser.view(app_id), browser.get(f"/api/applications/{app_id}/audit").json()


def decided(browser, case="A01"):
    app_id, view = browser.assessed(case)
    browser.correct(app_id, "bounce_count", "0")
    newest = browser.view(app_id)["assessment"]
    assert browser.decide(app_id, newest["id"], newest["recommendation"]).status_code in (200, 201)
    return app_id


@pytest.mark.parametrize("has_work", [False, True])
def test_guest_work_moves_whole_into_the_account(browser, has_work):
    """A new account takes the workspace over. An account with work of its own gets the applications added."""
    mine = signed_in().create() if has_work else None
    app_id, guest = decided(browser), browser.cookies[COOKIE]
    view, history = everything(browser, app_id)
    assert sign_in(browser, bring=True).status_code == 204
    after, later = everything(browser, app_id)
    assert after == view and later[:-1] == history and later[-1]["action"] == "moved_to_account"
    assert names(browser) == sorted(filter(None, [mine, app_id])) and account(browser)["applications"] == 1 + has_work
    document = view["documents"][0]["id"]
    assert browser.get(f"/api/documents/{document}/file").status_code == 200
    assert COOKIE not in browser.cookies
    old = Browser()  # a copy of the guest cookie opens nothing
    old.cookies.clear()
    old.cookies.set(COOKIE, guest)
    refused(old.get(f"/api/applications/{app_id}"), 401, "no_session")


def test_guest_work_stays_behind_unless_asked_for(browser):
    app_id = browser.create()
    sign_in(browser)
    assert names(browser) == []
    browser.post("/api/auth/logout")
    assert account(browser)["applications"] == 1 and names(browser) == [app_id]


def test_only_the_holder_of_the_guest_cookie_can_take_its_work(browser):
    app_id, thief = browser.create(), Browser()
    sign_in(thief, bring=True)
    assert names(thief) == [] and names(browser) == [app_id]
    refused(sign_in(browser, nonce=None, bring=True), 401, "sign_in_failed")  # and never without a valid sign-in
    assert names(browser) == [app_id]


def test_a_move_that_would_not_fit_changes_nothing(browser, monkeypatch):
    monkeypatch.setattr(settings, "max_applications", 2)
    owner = signed_in()
    mine = sorted([owner.create(), owner.create()])
    app_id = browser.create()
    assert "up to 2" in refused(sign_in(browser, bring=True), 409, "too_many_applications")
    assert names(browser) == [app_id] and names(owner) == mine and account(browser)["user"] is None
    assert sign_in(browser).status_code == 204  # without the guest work it still works


def test_the_same_guest_work_cannot_be_moved_twice(browser):
    app_id = browser.create()
    copies = []
    for _ in range(4):
        copy = Browser()
        copy.cookies.clear()
        copy.cookies.set(COOKIE, browser.cookies[COOKIE])
        copies.append(copy)
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda c: sign_in(c[1], str(c[0]), bring=True).status_code, enumerate(copies)))
    assert results.count(204) >= 1 and set(results) <= {204, 409}
    assert sql("SELECT count(*) FROM applications")[0][0] == 1
    assert sum(app_id in names(c) for c, r in zip(copies, results, strict=True) if r == 204) == 1


@pytest.mark.parametrize("has_work", [False, True])
def test_processing_carries_on_through_the_move(browser, server, has_work):
    if has_work:
        signed_in().create()
    app_id = browser.filled()

    class Moves(FakeLLM):
        def complete(self, *args):
            if len(self.calls) == 2:
                assert sign_in(browser, bring=True).status_code == 204
            return super().complete(*args)
    server.llm = Moves()
    run = browser.process(app_id, run=False)
    processing.process_run(uuid.UUID(run["id"]))
    view = browser.view(app_id)
    assert view["assessment"]["recommendation"] == "APPROVE" and view["run"]["attempt"] == 1
    assert sql("SELECT count(DISTINCT workspace_id) FROM (SELECT workspace_id FROM facts UNION ALL SELECT workspace_id FROM documents UNION ALL SELECT workspace_id FROM processing_runs) t")[0][0] == 1


# Migration

def test_existing_guest_work_survives_the_migration_both_ways(browser):
    app_id = decided(browser)
    before = everything(browser, app_id)
    signed_in().create()
    command.downgrade(ALEMBIC, "0001")
    assert sql("SELECT count(*) FROM applications")[0][0] == 1  # accounts cannot exist there
    # The previous version, still running during a deploy, writes workspaces like this.
    command.upgrade(ALEMBIC, "head")
    sql("INSERT INTO workspaces (id, token_hash) VALUES (gen_random_uuid(), 'from the previous version')")
    assert everything(browser, app_id) == before
