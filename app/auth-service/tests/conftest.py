"""Test set-up for auth-service.

The environment is set before `main` is imported, because the service reads its settings at import time.
Run with the test containers up: `make test-deps-up`, then `make test` from the repository root.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost:55432/clearledger_test")
os.environ.setdefault("JWT_SECRET", "unit-test-signing-secret")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

import main  # noqa: E402

PASSWORD = "CorrectHorse9!"


@pytest.fixture(autouse=True)
def clean_db():
    """Empty the users table before every test, so tests do not depend on each other."""
    main._ensure_tables()
    with main._ENGINE.begin() as conn:
        conn.execute(text("TRUNCATE TABLE users"))
    yield


@pytest.fixture
def client():
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def db_engine():
    engine = create_engine(os.environ["DATABASE_URL"])
    yield engine
    engine.dispose()


@pytest.fixture
def register(client):
    def _register(email="alice@example.com", password=PASSWORD):
        return client.post("/register", json={"email": email, "password": password})
    return _register


@pytest.fixture
def login(client):
    def _login(email="alice@example.com", password=PASSWORD):
        return client.post("/login", json={"email": email, "password": password})
    return _login
