"""Defects F7a and F7b from docs/handover/audit.md.

Each test asserts the CORRECT behaviour, so it fails today. `strict=True` means that when the fix lands and the test
starts passing, pytest reports an error (XPASS) until the marker is removed. The test then becomes a normal guard.
"""
import pytest
from sqlalchemy import text


@pytest.mark.xfail(strict=True, reason="F7a: an empty password is accepted at registration")
def test_F7a_empty_password_is_rejected(register):
    assert register(password="").status_code == 422


@pytest.mark.xfail(strict=True, reason="F7b: login ignores is_active, so deactivated users can log in")
def test_F7b_deactivated_user_cannot_log_in(register, login, db_engine):
    register()
    with db_engine.begin() as conn:
        conn.execute(text("UPDATE users SET is_active = false"))
    assert login().status_code == 401
