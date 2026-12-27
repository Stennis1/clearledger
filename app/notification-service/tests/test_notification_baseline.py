"""Behaviour of notification-service today that must be kept. Every test here passes before any M1 fix."""
from fastapi.testclient import TestClient

import main
from conftest import large_tx_event, publish, subscriber_count, wait_for


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "service": "notification-service"}


def test_startup_subscribes_to_ledger_events():
    with TestClient(main.app):
        assert wait_for(lambda: subscriber_count() == 1)


def test_large_transaction_event_becomes_alert(client, subscriber):
    publish(large_tx_event(user_id="user-a", amount=15000, tx_id="tx-42"))
    assert wait_for(lambda: len(main.alerts) == 1)
    alert = main.alerts[0]
    assert alert["alert_id"] == "ALT-0001"
    assert alert["type"] == "LARGE_TRANSACTION"
    assert alert["user_id"] == "user-a"
    assert alert["amount"] == 15000
    assert alert["direction"] == "debit"
    assert alert["transaction_id"] == "tx-42"
    assert "exceeds threshold" in alert["message"]


def test_other_event_types_are_ignored(subscriber):
    publish({"event": "something_else", "user_id": "user-a"})
    publish(large_tx_event(tx_id="marker"))
    assert wait_for(lambda: len(main.alerts) == 1)
    assert main.alerts[0]["transaction_id"] == "marker"


def test_malformed_json_is_ignored_and_listener_continues(subscriber):
    publish("{not json")
    publish(large_tx_event(tx_id="after-garbage"))
    assert wait_for(lambda: len(main.alerts) == 1)
    assert main.alerts[0]["transaction_id"] == "after-garbage"


def test_alerts_returns_total_and_last_50(client):
    main.alerts.extend({"alert_id": f"ALT-{i:04d}", "amount": i} for i in range(1, 61))
    body = client.get("/alerts").json()
    assert body["total"] == 60
    assert len(body["alerts"]) == 50
    assert body["alerts"][0]["alert_id"] == "ALT-0011"
    assert body["alerts"][-1]["alert_id"] == "ALT-0060"
