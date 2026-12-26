"""Behaviour of ledger-service today that must be kept. Every test here passes before any M1 fix."""
import json

import httpx
import respx

import main
from conftest import USER_A, USER_B


def post_tx(client, amount, direction="credit", description=None, **kw):
    return client.post("/transactions", json={"amount": amount, "direction": direction,
                                              "description": description}, **kw)


def test_health(raw_client):
    assert raw_client.get("/health").json() == {"status": "ok", "service": "ledger-service"}


def test_credit_returns_201_with_fields(api):
    r = post_tx(api.as_user(USER_A), 250.5, "credit", "Salary")
    assert r.status_code == 201
    body = r.json()
    assert body["user_id"] == "user-a"
    assert body["amount"] == 250.5
    assert body["direction"] == "credit"
    assert body["description"] == "Salary"
    assert body["id"] and body["created_at"]


def test_zero_and_negative_amounts_are_422(api):
    c = api.as_user(USER_A)
    assert post_tx(c, 0).status_code == 422
    assert post_tx(c, -5).status_code == 422


def test_bad_direction_is_400(api):
    assert post_tx(api.as_user(USER_A), 10, "sideways").status_code == 400


def test_non_numeric_amount_is_422(api):
    assert post_tx(api.as_user(USER_A), "lots").status_code == 422


def test_balance_is_credits_minus_debits(api):
    c = api.as_user(USER_A)
    post_tx(c, 100, "credit")
    post_tx(c, 30.25, "debit")
    r = c.get("/balance")
    assert r.status_code == 200
    assert r.json() == {"user_id": "user-a", "balance": 69.75}


def test_balance_only_counts_own_transactions(api):
    post_tx(api.as_user(USER_B), 500, "credit")
    assert api.as_user(USER_A).get("/balance").json()["balance"] == 0


def test_list_is_newest_first_and_own_only(api):
    c = api.as_user(USER_A)
    post_tx(c, 1, description="first")
    post_tx(c, 2, description="second")
    post_tx(api.as_user(USER_B), 3, description="other user")
    rows = api.as_user(USER_A).get("/transactions").json()
    assert [r["description"] for r in rows] == ["second", "first"]


def test_list_returns_at_most_100(api):
    db = main.SessionLocal()
    db.add_all([main.Transaction(user_id="user-a", amount=1, direction="credit") for _ in range(105)])
    db.commit()
    db.close()
    assert len(api.as_user(USER_A).get("/transactions").json()) == 100


def test_get_own_transaction(api):
    tx_id = post_tx(api.as_user(USER_A), 10).json()["id"]
    r = api.as_user(USER_A).get(f"/transactions/{tx_id}")
    assert r.status_code == 200 and r.json()["id"] == tx_id


def test_get_other_users_transaction_is_403(api):
    """BOLA control: user A cannot read user B's transaction."""
    tx_id = post_tx(api.as_user(USER_B), 10).json()["id"]
    assert api.as_user(USER_A).get(f"/transactions/{tx_id}").status_code == 403


def test_get_missing_transaction_is_404(api):
    assert api.as_user(USER_A).get("/transactions/does-not-exist").status_code == 404


def test_amount_at_threshold_publishes_large_transaction_event(api, events):
    tx = post_tx(api.as_user(USER_A), 10000, "debit").json()
    event = json.loads(events())
    assert event["event"] == "large_transaction"
    assert event["user_id"] == "user-a"
    assert event["amount"] == 10000
    assert event["direction"] == "debit"
    assert event["transaction_id"] == tx["id"]


def test_amount_below_threshold_publishes_nothing(api, events):
    post_tx(api.as_user(USER_A), 9999.99)
    assert events(timeout=0.5) is None


# ── The call to auth-service ────────────────────────────────────────────────────

def test_missing_authorization_header_is_422(raw_client):
    # Current behaviour: the header is a required parameter, so FastAPI answers 422, not 401.
    assert raw_client.get("/balance").status_code == 422


@respx.mock
def test_valid_token_is_checked_with_auth_service(raw_client):
    route = respx.get("http://auth.test/verify").mock(return_value=httpx.Response(200, json=USER_A))
    r = raw_client.get("/balance", headers={"Authorization": "Bearer good"})
    assert r.status_code == 200
    assert route.calls.last.request.headers["Authorization"] == "Bearer good"


@respx.mock
def test_rejected_token_is_401(raw_client):
    respx.get("http://auth.test/verify").mock(return_value=httpx.Response(401))
    assert raw_client.get("/balance", headers={"Authorization": "Bearer bad"}).status_code == 401


@respx.mock
def test_auth_service_unreachable_is_503(raw_client):
    respx.get("http://auth.test/verify").mock(side_effect=httpx.ConnectError("down"))
    assert raw_client.get("/balance", headers={"Authorization": "Bearer x"}).status_code == 503
