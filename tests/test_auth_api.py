import pytest
from fastapi.testclient import TestClient

from app import db

LOGIN = "/api/auth/login"
REGISTER = "/api/auth/register"
ME = "/api/auth/me"


def test_register_logs_in_and_logout_ends_the_session(new_user):
    user = new_user()
    assert user.get(ME).json()["email"] == user.email

    token = user.cookies["session"]
    assert user.post("/api/auth/logout").status_code == 204
    # The old cookie must be dead on the server, not just removed from the browser.
    user.cookies.set("session", token)
    assert user.get(ME).status_code == 401


def test_login_ignores_email_case(client, new_user):
    email = new_user().email
    browser = TestClient(client.app)
    response = browser.post(
        LOGIN, json={"email": email.upper(), "password": "demo-password"}
    )
    assert response.status_code == 200
    assert browser.get(ME).json()["email"] == email


def test_wrong_password_and_unknown_email_look_the_same(client, new_user):
    wrong = client.post(
        LOGIN, json={"email": new_user().email, "password": "wrong-password"}
    )
    unknown = client.post(
        LOGIN, json={"email": "nobody@example.com", "password": "wrong-password"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert "session" not in client.cookies


def test_duplicate_email_is_rejected(client, new_user):
    response = client.post(
        REGISTER, json={"email": new_user().email.upper(), "password": "demo-password"}
    )
    assert response.status_code == 409


@pytest.mark.parametrize(
    "email, password",
    [("not-an-email", "demo-password"), ("a@example.com", "short"), ("a@example.com", "x" * 129)],
)
def test_bad_registration_is_rejected(client, email, password):
    response = client.post(REGISTER, json={"email": email, "password": password})
    assert response.status_code == 422


def test_password_and_token_are_not_stored_in_plain_text(new_user):
    user = new_user()
    with db.connect() as conn:
        row = conn.execute(
            "SELECT password_hash, token_hash FROM users"
            " JOIN sessions ON user_id = users.id WHERE email = %s",
            (user.email,),
        ).fetchone()
    assert row["password_hash"].startswith("$argon2id$")
    assert row["token_hash"] != user.cookies["session"].encode()


def test_expired_session_is_rejected(new_user):
    user = new_user()
    with db.connect() as conn:
        conn.execute(
            "UPDATE sessions SET expires_at = now() - interval '1 second'"
            " WHERE user_id = (SELECT id FROM users WHERE email = %s)",
            (user.email,),
        )
    assert user.get(ME).status_code == 401


def test_cookie_is_secure_unless_switched_off(client, new_user, monkeypatch):
    email = new_user().email
    monkeypatch.delenv("COOKIE_SECURE")
    response = TestClient(client.app).post(
        LOGIN, json={"email": email, "password": "demo-password"}
    )
    cookie = response.headers["set-cookie"].lower()
    assert "secure" in cookie and "httponly" in cookie and "samesite=lax" in cookie


@pytest.mark.parametrize("origin", ["https://evil.example", "null"])
def test_cross_site_write_is_blocked(new_user, origin):
    user = new_user()
    response = user.post(
        "/api/checklist", json={"title": "Injected"}, headers={"Origin": origin}
    )
    assert response.status_code == 403


def test_same_site_write_is_allowed(new_user):
    response = new_user().post(
        "/api/checklist", json={"title": "Mine"}, headers={"Origin": "http://testserver"}
    )
    assert response.status_code == 201
