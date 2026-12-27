# ClearLedger: project instructions

ClearLedger is a small fintech ledger used to build and demonstrate a DevSecOps platform. This is a fork of
https://github.com/Osomudeya/clearledger (MIT, by Osomudeya Zudonu). Keep the licence and the credit.

## Read first

1. `PROJECT_STATUS.md`: current milestone and next task
2. `docs/handover/decisions.md`: nine adopted decisions and their reasons
3. `docs/handover/audit.md`: defects F1 to F20, roadmap, Definition of Done, risks

Do not repeat the audit. Reproduce a finding marked "read" before fixing it. If the code contradicts the audit, say so
and correct the audit.

## Working with the owner

- The owner is a software and cloud engineer building platform engineering skills. He wants to understand what is built.
- For each change explain: the concept, why this option, how the parts communicate, how to verify it, and how it fails.
- Make small, reversible choices yourself and record them in `docs/decisions/`.
- Stop and ask before anything that costs money or creates a cloud resource, deletes data or changes how it is stored,
  makes something public, weakens a security control, replaces a major technology, or adds more than a day of work.
- Money storage (decision 3) and the overdraft rule (decision 2) are adopted. Still show the migration before running it.

## Rules

1. Inspect before changing. Keep working functionality unless there is a stated reason.
2. One concern per branch and pull request. Never commit to `main` directly.
3. Pull requests target the owner's fork, never `Osomudeya/clearledger`.
4. Write a failing test before fixing a defect. Run the relevant tests after every change.
5. Never invent a result. Report what ran, what failed and what was not run.
6. Never commit credentials, tokens, keys, `.env` files or database data. Treat every password already in this
   repository as public.
7. Explain the consequence of any destructive command, then wait for approval.
8. Update documentation and `PROJECT_STATUS.md` in the same pull request.
9. Start a milestone only when the previous one meets its Definition of Done. M4 and M5 may run in either order.

## Laptop limits

HP EliteBook, i5-8350U (4 cores, 8 threads), 16 GB RAM, Ubuntu.

- Do NOT run `make setup` or `scripts/setup-cluster.sh`. They create a 12 GB virtual machine.
- Use Docker Compose for M1. Use k3d from M3, capped at 8 GB.
- Run one profile at a time: core, core + security, or core + observability. Do not run Falco locally.
- Stop and clean up if free disk space falls below 20 GB. Ask before pruning volumes.
- Never register a self-hosted GitHub runner. Use GitHub-hosted runners.

## Architecture

| Path | Contents |
|---|---|
| `app/auth-service` | Registration, login, HS256 tokens, `/verify` (FastAPI, PostgreSQL) |
| `app/ledger-service` | Transactions and balance. Calls auth on every request, publishes to Redis |
| `app/notification-service` | Redis subscriber, alerts API |
| `app/frontend` | Static JavaScript page on nginx |
| `infra/` | Kustomize manifests, Kyverno policies, Falco rules, Argo CD application |
| `stages/` | The original lab, one folder per stage. `stage-8-aws-migration` is frozen reference |

Many files still mention `docs/LAB-GUIDE.md`. It is not in the repository.

## Commands

Verified during the audit, against the services running outside containers:

```bash
BASE_URL=http://localhost:3000 bash scripts/test-frontend-integration.sh   # 12 of 12 passed
BASE_URL=http://localhost:3000 bash scripts/dast/smoke.sh                  # passed
kustomize build infra/manifests                                            # 33 resources
```

Not yet verified:

```bash
docker compose -f docker-compose.integration.yml up --build -d   # expected to stall, see F8
```

Unit tests, verified on the laptop on 26 December 2026 (40 passed, 14 expected failures):

```bash
make test-venv        # once: .venv with the services' and test requirements
make test-deps-up     # throwaway PostgreSQL and Redis on 127.0.0.1:55432 and :56379
make test             # each service in its own pytest session, with branch coverage
make test-deps-down   # remove the test containers
```

Defect tests are strict expected failures (`xfail(strict=True)`). When a fix makes one pass, remove its marker.
See `docs/decisions/0001-test-strategy.md`.

## Target choices

k3d, Kustomize, Gateway API, GitHub Actions, Argo CD, Kyverno CEL policies (not `ClusterPolicy`), OpenBao, Cosign
keyless signing, Syft, Trivy, Gitleaks, Semgrep, Checkov, Prometheus, Grafana, Loki, Alloy, Tempo, OpenTofu, AKS.
Pin tools by version, actions by commit and images by digest. Check current documentation before choosing a version.
