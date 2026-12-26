"""Defects F1, F2, F4 and F5 from docs/handover/audit.md, as seen from notification-service.

Each test asserts the CORRECT behaviour, so it fails today. `strict=True` turns an unexpected pass into an error,
so the pull request that fixes a defect must also remove its marker.

Every request to /alerts sends a bearer token and auth-service's /verify is faked with respx at the URL contract
ledger-service already uses (AUTH_SERVICE_URL + /verify). That way fixing F1 does not break the F2 and F5 tests.
If the F1 fix verifies tokens another way, these fakes change with it.
"""
import importlib

import httpx
import pytest
import redis
import respx
from fastapi.testclient import TestClient

import main
from conftest import USER_A, USER_B, kill_subscribers, large_tx_event, publish, redis_conn, wait_for

TOKEN_A = {"Authorization": "Bearer token-a"}


def fake_auth():
    def verify(request):
        if request.headers.get("Authorization") == "Bearer token-a":
            return httpx.Response(200, json=USER_A)
        if request.headers.get("Authorization") == "Bearer token-b":
            return httpx.Response(200, json=USER_B)
        return httpx.Response(401, json={"detail": "Invalid or expired token"})
    respx.get("http://auth.test/verify").mock(side_effect=verify)


@pytest.mark.xfail(strict=True, reason="F1: /alerts answers without a login")
@respx.mock
def test_F1_alerts_without_token_is_401(client):
    fake_auth()
    assert client.get("/alerts").status_code == 401


@pytest.mark.xfail(strict=True, reason="F1: /alerts ignores the token, so a forged one works")
@respx.mock
def test_F1_alerts_with_forged_token_is_401(client):
    fake_auth()
    assert client.get("/alerts", headers={"Authorization": "Bearer forged"}).status_code == 401


@pytest.mark.xfail(strict=True, reason="F1: every user's alerts are shown to everyone")
@respx.mock
def test_F1_user_sees_only_own_alerts(client, subscriber):
    fake_auth()
    publish(large_tx_event(user_id="user-a", tx_id="tx-a"))
    publish(large_tx_event(user_id="user-b", tx_id="tx-b"))
    wait_for(lambda: len(main.alerts) == 2)
    body = client.get("/alerts", headers=TOKEN_A).json()
    assert {a["user_id"] for a in body["alerts"]} == {"user-a"}


@pytest.mark.xfail(strict=True, reason="F2: one infinite amount makes /alerts answer 500 for everyone")
@respx.mock
def test_F2_infinite_amount_does_not_break_alerts(client, subscriber):
    fake_auth()
    # ledger-service serialises float('inf') with json.dumps, which writes the non-standard token Infinity.
    publish('{"event": "large_transaction", "user_id": "user-a", "amount": Infinity, "direction": "credit", '
            '"transaction_id": "tx-inf", "timestamp": "2026-12-26T12:00:00"}')
    publish(large_tx_event(tx_id="tx-normal"))

    def alerts_ok():
        r = client.get("/alerts", headers=TOKEN_A)
        return r.status_code == 200 and any(a["transaction_id"] == "tx-normal" for a in r.json()["alerts"])

    wait_for(alerts_ok)
    assert client.get("/alerts", headers=TOKEN_A).status_code == 200


def _recovered_or_reports_unhealthy(client, tx_id):
    """Correct behaviour after a lost connection: the alert still arrives, or /health stops saying ok."""
    if wait_for(lambda: any(a.get("transaction_id") == tx_id for a in main.alerts), timeout=5):
        return True
    return client.get("/health").json().get("status") != "ok" or client.get("/health").status_code != 200


@pytest.mark.xfail(strict=True, reason="F4: after Redis drops the connection, alerts stop and /health says ok")
@respx.mock
def test_F4_listener_recovers_or_reports_unhealthy_after_connection_loss(client, subscriber):
    fake_auth()
    # Simulates a Redis restart without restarting the container: drop every pub/sub connection.
    redis_conn().execute_command("CLIENT", "KILL", "TYPE", "pubsub")
    # Give a reconnecting listener time to come back before publishing.
    wait_for(lambda: redis_conn().pubsub_numsub("ledger-events")[0][1] == 1, timeout=5)
    publish(large_tx_event(tx_id="tx-after-restart"))
    assert _recovered_or_reports_unhealthy(client, "tx-after-restart")


@pytest.mark.xfail(strict=True, reason="F4 (found 26 Dec 2026): a JSON event with a missing field kills the listener")
@respx.mock
def test_F4_event_missing_a_field_does_not_stop_later_alerts(client, subscriber):
    fake_auth()
    publish({"event": "large_transaction", "user_id": "user-a"})  # no amount, direction or transaction_id
    publish(large_tx_event(tx_id="tx-after-bad-event"))
    assert _recovered_or_reports_unhealthy(client, "tx-after-bad-event")


@pytest.mark.xfail(strict=True, reason="F5: alerts are kept in memory and vanish on restart")
@respx.mock
def test_F5_alert_survives_service_restart(subscriber):
    fake_auth()
    publish(large_tx_event(user_id="user-a", tx_id="tx-before-restart"))
    assert wait_for(lambda: len(main.alerts) == 1)

    # Simulate a restart: stop the listener and re-run the module, as a new process would.
    kill_subscribers()
    importlib.reload(main)

    body = TestClient(main.app, raise_server_exceptions=False).get("/alerts", headers=TOKEN_A).json()
    assert any(a["transaction_id"] == "tx-before-restart" for a in body["alerts"])
