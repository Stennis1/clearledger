"""Test set-up for notification-service.

The service listens to Redis on a background thread that is never stopped. Tests therefore do not rely on the app's
startup hook (except one test). Instead the `subscriber` fixture starts one listener thread for the test and, at the
end, cuts every Redis pub/sub connection (`CLIENT KILL TYPE pubsub`). Today that kills the thread, which is defect F4,
used here as a convenient way to stop it.
"""
import os
import sys
import threading
import time
from pathlib import Path

os.environ.setdefault("REDIS_URL", "redis://localhost:56379/2")
os.environ.setdefault("AUTH_SERVICE_URL", "http://auth.test")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import json  # noqa: E402

import pytest  # noqa: E402
import redis  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402

USER_A = {"user_id": "user-a", "email": "a@example.com", "valid": True}
USER_B = {"user_id": "user-b", "email": "b@example.com", "valid": True}


def redis_conn():
    return redis.from_url(os.environ["REDIS_URL"], decode_responses=True)


def subscriber_count():
    return redis_conn().pubsub_numsub("ledger-events")[0][1]


def wait_for(predicate, timeout=3.0, step=0.05):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(step)
    return False


def kill_subscribers():
    redis_conn().execute_command("CLIENT", "KILL", "TYPE", "pubsub")
    wait_for(lambda: subscriber_count() == 0)


def publish(event):
    data = event if isinstance(event, str) else json.dumps(event)
    redis_conn().publish("ledger-events", data)


def large_tx_event(user_id="user-a", amount=15000, tx_id="tx-1", direction="debit"):
    return {"event": "large_transaction", "user_id": user_id, "amount": amount, "direction": direction,
            "transaction_id": tx_id, "timestamp": "2026-12-26T12:00:00"}


@pytest.fixture(autouse=True)
def clean_state():
    kill_subscribers()
    main.alerts.clear()
    yield
    kill_subscribers()


@pytest.fixture
def client():
    # Not used as a context manager, so the app's startup hook does not start another listener.
    return TestClient(main.app, raise_server_exceptions=False)


@pytest.fixture
def subscriber():
    """Start one listener thread and wait until Redis shows it subscribed."""
    t = threading.Thread(target=main.start_subscriber, daemon=True)
    t.start()
    assert wait_for(lambda: subscriber_count() == 1), "listener did not subscribe"
    return t
