"""Behaviour of auth-service today that must be kept. Every test here passes before any M1 fix."""
from datetime import datetime, timedelta, timezone

from jose import jwt

import main
from conftest import PASSWORD


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "auth-service"}


def test_register_returns_201_with_id_and_email(register):
    r = register()
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "alice@example.com"
    assert body["user_id"]


def test_password_is_stored_hashed(register, db_engine):
    from sqlalchemy import text
    register()
    with db_engine.connect() as conn:
        stored = conn.execute(text("SELECT hashed_password FROM users")).scalar_one()
    assert stored != PASSWORD
    assert stored.startswith("$2")  # bcrypt


def test_duplicate_email_is_409(register):
    register()
    assert register().status_code == 409


def test_invalid_email_is_422(register):
    assert register(email="not-an-email").status_code == 422


def test_login_returns_bearer_token_for_the_user(register, login):
    user_id = register().json()["user_id"]
    r = login()
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["user_id"] == user_id
    assert body["access_token"]


def test_login_with_wrong_password_is_401(register, login):
    register()
    assert login(password="wrong-password").status_code == 401


def test_login_with_unknown_email_is_401(login):
    assert login(email="nobody@example.com").status_code == 401


def test_verify_accepts_a_valid_token(client, register, login):
    user_id = register().json()["user_id"]
    token = login().json()["access_token"]
    r = client.get("/verify", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json() == {"user_id": user_id, "email": "alice@example.com", "valid": True}


def test_verify_without_token_is_rejected(client):
    # HTTPBearer rejects a missing header before our code runs.
    assert client.get("/verify").status_code in (401, 403)


def test_verify_rejects_garbage_token(client):
    r = client.get("/verify", headers={"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401


def _token(secret, minutes=5, **overrides):
    now = datetime.now(timezone.utc)
    payload = {"sub": "u-1", "email": "x@example.com", "iat": now, "exp": now + timedelta(minutes=minutes),
               "iss": "auth-service"}
    payload.update(overrides)
    return jwt.encode(payload, secret, algorithm="HS256")


def test_verify_rejects_token_signed_with_another_secret(client):
    r = client.get("/verify", headers={"Authorization": f"Bearer {_token('attacker-secret')}"})
    assert r.status_code == 401


def test_verify_rejects_expired_token(client):
    r = client.get("/verify", headers={"Authorization": f"Bearer {_token('unit-test-signing-secret', minutes=-1)}"})
    assert r.status_code == 401


def test_verify_rejects_alg_none_token(client):
    header = "eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0"  # {"alg":"none","typ":"JWT"}
    payload = jwt.encode({"sub": "u-1", "email": "x@example.com"}, "k", algorithm="HS256").split(".")[1]
    r = client.get("/verify", headers={"Authorization": f"Bearer {header}.{payload}."})
    assert r.status_code == 401


def test_secret_rotation_accepts_old_secret_and_signs_with_new(client, monkeypatch, register):
    """JWT_SECRET may hold several lines: the first signs, any of them verifies."""
    old_token = _token("unit-test-signing-secret")
    monkeypatch.setenv("JWT_SECRET", "rotated-secret\nunit-test-signing-secret")
    assert client.get("/verify", headers={"Authorization": f"Bearer {old_token}"}).status_code == 200
    new_token = main.create_token("u-2", "y@example.com")
    assert jwt.decode(new_token, "rotated-secret", algorithms=["HS256"])["sub"] == "u-2"


def test_token_lifetime_is_60_minutes(register, login):
    register()
    token = login().json()["access_token"]
    claims = jwt.get_unverified_claims(token)
    assert claims["exp"] - claims["iat"] == 60 * 60
    assert claims["iss"] == "auth-service"
