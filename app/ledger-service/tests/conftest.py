"""Test set-up for ledger-service.

ledger-service connects to PostgreSQL and builds its Redis client when `main` is imported, so the environment must be
set first. Most tests replace the call to auth-service with fixed users (FastAPI dependency override); the tests of
that call itself fake auth's /verify with respx.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost:55432/clearledger_test")
os.environ.setdefault("REDIS_URL", "redis://localhost:56379/1")
os.environ.setdefault("AUTH_SERVICE_URL", "http://auth.test")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
import redis  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

import main  # noqa: E402

USER_A = {"user_id": "user-a", "email": "a@example.com", "valid": True}
USER_B = {"user_id": "user-b", "email": "b@example.com", "valid": True}


@pytest.fixture(autouse=True)
def clean_state():
    with main.engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE transactions"))
    redis.from_url(os.environ["REDIS_URL"]).flushdb()
    yield
    main.app.dependency_overrides.clear()


class _Client:
    """TestClient wrapper that lets a test switch the logged-in user."""

    def __init__(self, tc):
        self.tc = tc

    def as_user(self, user):
        main.app.dependency_overrides[main.get_current_user] = lambda: user
        return self.tc


@pytest.fixture
def api():
    # raise_server_exceptions=False: an unhandled error becomes a 500 response, as a real client would see it.
    with TestClient(main.app, raise_server_exceptions=False) as tc:
        yield _Client(tc)


@pytest.fixture
def raw_client():
    """Client with no auth override, for testing the call to auth-service."""
    with TestClient(main.app, raise_server_exceptions=False) as tc:
        yield tc


@pytest.fixture
def events():
    """Subscribe to the ledger-events channel before the test acts, and return a reader."""
    sub = redis.from_url(os.environ["REDIS_URL"], decode_responses=True).pubsub()
    sub.subscribe("ledger-events")
    sub.get_message(timeout=1)  # subscription confirmation

    def read(timeout=1.0):
        msg = sub.get_message(ignore_subscribe_messages=True, timeout=timeout)
        return None if msg is None else msg["data"]

    yield read
    sub.close()
