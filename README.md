# Wiremit Transfers Service (v1)

A first version of Wiremit's USD transfer service built with **Python (Flask)**, **PostgreSQL**, **Docker Compose**, and **GitHub Actions CI**.

## Where I Chose to Focus (and Why)

Every required task is implemented and tested, with extra depth in **DevOps & CI**:

- **Production-ready container image (`Dockerfile`):** Multi-stage build on `python:3.12-slim` isolating dependencies in `/opt/venv`, running under a dedicated non-root user (`appuser`) behind Gunicorn (`exec gunicorn` for clean `SIGTERM` handling) with a built-in container `HEALTHCHECK`.
- **One-command orchestration (`docker-compose.yml`):** Starts PostgreSQL 16 and the Flask API together, waits for `pg_isready` before booting the API, automatically applies `schema.sql` and `seed.sql` on initialization, and mounts `queries.sql` read-only for repeatable query verification.
- **12-factor configuration (`.env.example`):** All database and runtime settings are injected via environment variables with safe local defaults; real credentials are never committed.
- **3-stage GitHub Actions CI (`.github/workflows/ci.yml`):**
  1. `lint` — runs `flake8` and validates `docker compose config --quiet`.
  2. `test` — spins up a real `postgres:16-alpine` service container and runs the full `pytest` suite (fee unit tests, API endpoint tests, real PostgreSQL lifecycle tests, and automated assertions on all three `queries.sql` queries).
  3. `docker-smoke` — builds and boots the full `docker compose` stack, runs live HTTP checks against the containerized API, executes `queries.sql`, and tears everything down cleanly.

Moving real money reliably starts with reproducible environments, automated database verification, and zero-surprise deployments.

The work is also committed incrementally per task so the repository history is easy to review.

---

## Project Structure

```text
.
├── app/
│   ├── templates/
│   │   └── index.html   # Lightweight browser UI for creating, filtering, and cancelling transfers
│   ├── __init__.py      # Flask app factory, logging, error handlers
│   ├── config.py        # Environment-based configuration
│   ├── db.py            # Pooled psycopg3 PostgreSQL repository
│   ├── fees.py          # Exact Decimal fee calculation & validation
│   └── routes.py        # REST API & UI endpoints
├── tests/
│   ├── test_fees.py                 # Task 2 unit tests
│   ├── test_api.py                  # Task 3 fast API endpoint tests
│   └── test_integration_postgres.py # Real PostgreSQL + queries.sql tests
├── .github/workflows/ci.yml         # CI pipeline (lint, test, docker smoke)
├── Dockerfile                       # Multi-stage non-root Gunicorn image
├── docker-compose.yml               # One-command API + PostgreSQL stack
├── .env.example                     # Safe environment variable template
├── schema.sql                       # Tables, keys, CHECK constraints, indexes
├── seed.sql                         # Synthetic sample data (4 customers, 5 recipients, 12 transfers)
├── queries.sql                      # Task 1 reporting queries (a, b, c)
└── wsgi.py                          # Gunicorn / Flask entrypoint
```

---

## Quick Start (Docker)

### Prerequisites
- Docker Desktop (or Docker Engine with Docker Compose v2)

### Start the service
```bash
# Optional: customize local environment variables
cp .env.example .env

# Build and start PostgreSQL (with schema + seed data) and the API
# in the background, waiting until both containers are healthy
docker compose up -d --build --wait

# Verify both containers report "(healthy)"
docker compose ps
```

The web UI and API are available at `http://localhost:8000` (open `http://localhost:8000/` in your browser to create, filter, and cancel transfers visually).

> Prefer to watch the startup logs in the foreground instead? Use `docker compose up --build` — it starts the exact same stack in your terminal (press `Ctrl+C` to stop). The rest of this README assumes the detached (`-d`) variant so your terminal stays free for the commands below.

### Reset to a clean database (useful for demos)
```bash
docker compose down -v
docker compose up -d --build --wait
```

---

## Trying the API

```bash
# 1. Health check
curl http://localhost:8000/health

# 2. Create a valid transfer (USD 100.00 -> fee 3.00, total 103.00)
curl -X POST http://localhost:8000/transfers \
  -H "Content-Type: application/json" \
  -d '{"customerId": 1, "recipientId": 2, "amount": 100.00}'

# 3. Try an invalid transfer (amount below USD 10.00 -> HTTP 400)
curl -X POST http://localhost:8000/transfers \
  -H "Content-Type: application/json" \
  -d '{"customerId": 1, "recipientId": 2, "amount": 5.00}'

# 4. Get a single transfer
curl http://localhost:8000/transfers/13

# 5. Cancel a PENDING transfer (returns 409 if not PENDING)
curl -X PATCH http://localhost:8000/transfers/13/cancel

# 6. List a customer's transfers (newest first, optional ?status= filter)
curl "http://localhost:8000/customers/1/transfers"
curl "http://localhost:8000/customers/1/transfers?status=PENDING"
```

---

## Running the SQL Reporting Queries

With the Docker stack running:

```bash
docker compose exec db psql -U wiremit -d wiremit -f /queries/queries.sql
```

This runs:
- **(a)** `PENDING` transfers older than 1 hour, joined with customer and recipient names.
- **(b)** Monthly total amount and total fees per customer, highest first.
- **(c)** Customers who have never sent a transfer.

---

## Running Tests Locally

### Fast unit & API tests (no database required)
```bash
python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows PowerShell:
# .\.venv\Scripts\Activate.ps1

pip install -r requirements-dev.txt
pytest -v
flake8 app tests wsgi.py
```

### Full suite including real PostgreSQL integration tests
With `docker compose up -d db` running (or any local PostgreSQL instance):

```bash
TEST_DATABASE_URL="postgresql://wiremit:change_me_local_dev@localhost:5432/wiremit" pytest -v
```

> Note: Running the integration tests resets the target database tables using `schema.sql` and `seed.sql`, so only point `TEST_DATABASE_URL` at a local/disposable database.

---

## Summary of Fixes to `calculate_fee` (Task 2)

The original implementation had five issues:
1. **Wrong rate:** Used `0.3` (30%) instead of `0.03` (3%).
2. **Comparison instead of assignment:** `fee == 2` evaluated a boolean and discarded it instead of setting `fee = 2`.
3. **Whole-dollar rounding:** `round(fee)` rounded to 0 decimal places instead of 2 decimal places (cents).
4. **Binary floating-point arithmetic:** `float` introduces representation drift in currency calculations; replaced with exact `decimal.Decimal` arithmetic quantized to `0.01` with `ROUND_HALF_UP`.
5. **Missing validation:** Added checks rejecting non-numeric values, booleans, non-finite values, more than 2 decimal places, and amounts outside USD `10.00`–`1000.00`.

---

## Assumptions

- **Monthly totals query (b):** Counts `PENDING` and `PAID` transfers and excludes `FAILED` and `CANCELLED` transfers, since failed or cancelled transfers do not represent settled volume or fee revenue.
- **Money representation in JSON:** Monetary values (`amount`, `fee`, `total`) are formatted as exact 2-decimal strings (e.g. `"103.00"`) rather than JSON floats to prevent rounding drift in clients.
- **Amount precision & bounds:** Transfer amounts must be between `10.00` and `1000.00` USD inclusive and have at most 2 decimal places.
- **Recipient ownership at both layers:** Ownership is validated in the API (returning a clear `400` message) and also enforced at the database layer via a composite foreign key `(recipient_id, customer_id) -> recipients(id, customer_id)`.
- **Status filter:** `GET /customers/{id}/transfers?status=` is case-insensitive and returns `400` for unknown statuses.
- **Synthetic data only:** All names, emails (`example.com`), and phone numbers in `seed.sql` are synthetic placeholders.

---

## What I Would Do Next

1. **Idempotency keys on `POST /transfers`:** Require an `Idempotency-Key` header stored with a unique constraint so network retries never create duplicate transfers.
2. **Database migrations:** Introduce Alembic (or Sqitch/Flyway) for versioned, reversible schema changes instead of init-time SQL scripts.
3. **Authentication & authorization:** Add JWT/OAuth2 authentication so customers can only view and initiate transfers for their own accounts.
4. **Immutable ledger & audit trail:** Record transfer state transitions (`PENDING -> PAID/CANCELLED/FAILED`) with actor, timestamp, and reason for reconciliation and compliance.
5. **Observability & CI hardening:** Add structured JSON logging with correlation IDs, Prometheus metrics, pagination on `GET /customers/{id}/transfers`, and Trivy container vulnerability scanning in GitHub Actions.
