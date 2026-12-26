# Troubleshooting the unit tests

| Symptom | Cause | Fix |
|---|---|---|
| `connection refused` on port 55432 or 56379 | Test containers are not running | `make test-deps-up` |
| `port is already allocated` on `make test-deps-up` | Another program uses 55432 or 56379 | `ss -ltnp \| grep -E '55432\|56379'`, stop that program, or change both the port in `docker-compose.test.yml` and the URL in the service's `tests/conftest.py` |
| `.venv/bin/pytest: No such file` | No virtual environment | `make test-venv` |
| A test reports `XPASS(strict)` and fails | A defect has been fixed, so its expected-failure test now passes | Good news. Remove that test's `@pytest.mark.xfail` marker in the same pull request |
| A notification test hangs, then fails after 30 s | A listener did not subscribe or did not stop | Check Redis with `docker compose -f docker-compose.test.yml exec redis redis-cli pubsub numsub ledger-events` |
| `ModuleNotFoundError: main` or tests from another service run | pytest was run on more than one service at once | Run one service per session: `make test`, or `.venv/bin/pytest app/<service>` |

To see why an expected failure fails, run it as an ordinary test:
`.venv/bin/pytest app/ledger-service --runxfail -k F6`.
