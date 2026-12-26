"""Defects F2, F3 and F6 from docs/handover/audit.md, as seen from ledger-service.

Each test asserts the CORRECT behaviour, so it fails today. `strict=True` turns an unexpected pass into an error,
so the pull request that fixes a defect must also remove its marker.

Choices fixed here (see docs/decisions/0001-test-strategy.md): an overdraft answers 409 Conflict, and a retry is
recognised by the `Idempotency-Key` header. These tests use today's `amount` field; M1 pull request 3 (minor units)
updates them if the API shape changes.
"""
import pytest
import redis
from sqlalchemy import text

import main
from conftest import USER_A


def post_raw(client, body, headers=None):
    return client.post("/transactions", content=body,
                       headers={"Content-Type": "application/json", **(headers or {})})


@pytest.mark.xfail(strict=True, reason="F2: an amount of 1e999 (infinity) is accepted")
def test_F2_infinite_amount_is_rejected(api):
    c = api.as_user(USER_A)
    r = post_raw(c, '{"amount": 1e999, "direction": "credit"}')
    assert r.status_code == 422
    balance = c.get("/balance").json()["balance"]
    assert isinstance(balance, (int, float))


class _RedisDown:
    def publish(self, *args, **kwargs):
        raise redis.ConnectionError("Redis is down")


@pytest.mark.xfail(strict=True, reason="F3a: Redis down makes a saved large transaction answer 500")
def test_F3a_large_transaction_succeeds_while_redis_is_down(api, monkeypatch):
    monkeypatch.setattr(main, "redis_client", _RedisDown())
    r = api.as_user(USER_A).post("/transactions", json={"amount": 20000, "direction": "credit"})
    assert r.status_code == 201


@pytest.mark.xfail(strict=True, reason="F3b: a retried request is stored twice; no idempotency key support")
def test_F3b_retry_with_same_idempotency_key_stores_one_transaction(api):
    c = api.as_user(USER_A)
    headers = {"Idempotency-Key": "4f1c2a8e-retry-test"}
    body = {"amount": 20000, "direction": "credit"}
    first = c.post("/transactions", json=body, headers=headers)
    second = c.post("/transactions", json=body, headers=headers)
    with main.engine.connect() as conn:
        count = conn.execute(text("SELECT count(*) FROM transactions WHERE user_id = 'user-a'")).scalar_one()
    assert count == 1
    assert first.json()["id"] == second.json()["id"]


@pytest.mark.xfail(strict=True, reason="F6a: fractions of a cent are accepted")
def test_F6a_fraction_of_a_cent_is_rejected(api):
    r = api.as_user(USER_A).post("/transactions", json={"amount": 0.001, "direction": "credit"})
    assert r.status_code == 422


@pytest.mark.xfail(strict=True, reason="F6b: a debit can overdraw the balance (decision 2 forbids it)")
def test_F6b_debit_larger_than_balance_is_409(api):
    c = api.as_user(USER_A)
    r = c.post("/transactions", json={"amount": 5000, "direction": "debit"})
    assert r.status_code == 409
    assert c.get("/balance").json()["balance"] == 0
