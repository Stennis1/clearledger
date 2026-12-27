# 0001 Test strategy for milestone 1

- **Date:** 26 December 2026
- **Status:** Adopted. Small and reversible.

## Context

The services had no unit tests. CLAUDE.md rule 4 requires a failing test before each defect is fixed, and the M1
Definition of Done requires at least 80% branch coverage and a passing test for each of F1 to F8.

## Decision

1. **pytest with FastAPI's `TestClient`, one session per service.** All three services import a module called `main`,
   so one session would mix them up. `make test` runs the three in turn.
2. **Real PostgreSQL 16 and Redis 7 in throwaway containers** (`docker-compose.test.yml`), data in memory (tmpfs),
   ports bound to 127.0.0.1 only (55432 and 56379). Not SQLite, because the overdraft fix (decision 2) relies on
   `SELECT … FOR UPDATE`, which SQLite does not have.
3. **Fakes at the boundary.** Ledger and notification tests fake auth-service's `/verify` with `respx`, or replace
   the logged-in user with a FastAPI dependency override. Redis failures are simulated by replacing the client or by
   `CLIENT KILL TYPE pubsub`. Internal functions are not mocked.
4. **Defects are strict expected failures.** Each defect test asserts the correct behaviour and carries
   `@pytest.mark.xfail(strict=True, reason="F<n>: …")`. The suite stays green while the defect exists. When a fix
   makes the test pass, pytest reports an error (XPASS), so the fixing pull request must remove the marker.
5. **No test asserts a defect.** Characterisation tests cover only behaviour to keep.

## Choices the defect tests fix in advance

| Choice | Value | Reason |
|---|---|---|
| Status code for an overdraft (F6b) | `409 Conflict` | The request is valid, but conflicts with the account's current state |
| Header that marks a retry (F3b) | `Idempotency-Key` | The name used by the IETF draft and by Stripe and similar APIs |
| What counts as fixing F4 | The alert still arrives after a lost connection, *or* `/health` stops saying ok | Either is acceptable. Silent loss is not |
| How notification checks a token (F1) | Calls auth-service `/verify`, like ledger-service | Matches today's contract. The fakes change if the fix verifies tokens another way |
| Amount field | Today's `amount` | M1 pull request 3 (minor units) updates F2, F6a and F6b if the API shape changes |

## Consequences

- The tests need Docker for two small containers, about 150 MB of memory together.
- Notification tests stop each listener thread by cutting its Redis connection. pytest's warning about the dying
  thread is filtered in `pytest.ini` until F4 is fixed. Remove that filter with the F4 fix.
- F8 (Compose health check) is not covered here. It needs a container build and comes with M1 pull request 2.

## Change it if

The tests become slow enough to discourage running them. Then move the Redis-thread tests behind a marker.
