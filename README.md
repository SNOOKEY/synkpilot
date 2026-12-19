# SynkPilot

**Out-of-order feeds. Withdrawn contracts. Two companies sharing the same supplier names and document IDs. SynkPilot never guesses.**

SynkPilot is a production-minded Python + FastAPI + PostgreSQL (Neon-ready) service built for procurement teams who need **exact, cited payment terms**—and need the API to say *"insufficient evidence"* or *"conflicting evidence"* whenever answering confidently would be wrong.

![SynkPilot 3D Architecture](docs/architecture-3d.jpg)

> **Demo Link:** [Watch Full Demo](https://docs.google.com/videos/d/1pRbkuuAVh8diF7n-Q48UjDw16cjrHtQtBiViXANFXb0/play?usp=sharing) · **Launch Clip:** [Watch `launch_clip.mp4`](video/out/launch_clip.mp4) · **Live Service:** https://synkpilot.onrender.com

---

## Why SynkPilot Exists

Real-world document feeds are messy:
- **Retries & duplicates** hit your ingestion endpoint twice—or arrive with a new `event_id` for the same revision.
- **Out-of-order revisions** deliver `revision 2` *after* `revision 3` has already landed.
- **Withdrawals** yank a document at `revision 4`, and delayed `revision 3` updates try to bring it back from the dead.
- **Multi-tenant collisions** mean *Alder* and *Birch* both have `terms-01` for *Kite Bearings*—with completely different payment terms.
- **Role-based visibility** means `operations` must never see `finance`-only amendments—and must **never** fall back to an older `operations` revision when the latest revision is restricted.

SynkPilot turns that chaos into deterministic, auditable truth backed by Postgres.

---

## How It Refuses to Be Wrong

### 1. Atomic, Race-Safe Ingestion (`POST /events`)
Every event is processed inside a single Postgres transaction serialized per `(company_id, document_id)` using `pg_advisory_xact_lock(hashtext(company_id), hashtext(document_id))`:

| Incoming Event Condition | HTTP | Machine Status | Document State |
| --- | --- | --- | --- |
| Higher `revision` (`upsert` or `withdraw`) | `200` | `applied` | Replaces `documents` latest state (or writes withdrawal tombstone) |
| Older `revision` than `latest_revision` | `200` | `stale` | Recorded in `document_events`; `documents` untouched |
| Same `event_id` + identical payload (any key order) | `200` | `retry` | Idempotent no-op |
| Same `event_id` + changed payload | `409` | — | Rejected; transaction rolled back |
| New `event_id` + same `(document_id, revision)` + same business fields | `200` | `duplicate_revision` | Recorded in `document_events`; `documents` untouched |
| New `event_id` + same `(document_id, revision)` + different business fields | `409` | — | Rejected (even if revision is already stale) |

- **Zero trust in request body tenancy**: `company_id` is derived strictly from the SHA-256-hashed bearer token (`AUTH_TOKENS_JSON`). Unknown fields (such as `company`) are rejected (`422`). Reader tokens cannot ingest (`403`).

### 2. Evidence-Backed Q&A (`POST /answers`)
Answers `"What are the payment terms?"` (case- and whitespace-insensitive) for a supplier (case-insensitive exact match after trimming):
- Scans only **latest, non-withdrawn, visible** revisions (`operations` sees `operations`; `finance` sees `operations` + `finance`).
- Extracts exact lines matching `Payment terms: net N days.` (`N` positive integer).
- Returns one of three crystal-clear outcomes:
  - **`answered`**: All visible supporting lines agree → returns `net_days` + exact `citations` (`document_id`, `revision`, `line`).
  - **`conflicting_evidence`**: Visible latest revisions disagree → returns `net_days: null` + all `citations`.
  - **`insufficient_evidence`**: No matching visible terms (absent, withdrawn, or restricted—identical response shape so restricted docs never leak existence).

---

## Stack & Key Components

- **API**: FastAPI + Uvicorn + Pydantic v2 (`StrictStr`, `StrictInt`, `extra="forbid"`)
- **Database**: PostgreSQL 16 / Neon Postgres via `psycopg` v3 + `psycopg_pool`
- **Migrations**: Versioned SQL in [`migrations/0001_init.sql`](migrations/0001_init.sql) tracked by [`synkpilot-migrate`](src/synkpilot/migrate.py) with SHA-256 checksums in `schema_migrations`
- **Routes & Probes**: `GET /` (status page), `GET /docs` (OpenAPI UI), `GET /healthz` (liveness), and `GET /readyz` (DB connectivity + migration verification)
- **Tooling**: `uv`, Docker / Docker Compose, `pytest` (unit + real multi-connection Postgres concurrency tests), `ruff`

### Neon Pooling & Transaction Design
- **`DIRECT_DATABASE_URL`** (Neon direct endpoint, **without** `-pooler`): Used by `synkpilot-migrate` for DDL migrations.
- **`DATABASE_URL`** (Neon pooled endpoint **with** `-pooler`, or local Postgres): Used by the FastAPI app.
- **No session state**: [`db.py`](src/synkpilot/db.py) sets `prepare_threshold=None` (disabling server-side prepared statements for PgBouncer transaction pooling), and [`ingest.py`](src/synkpilot/ingest.py) uses transaction-scoped `pg_advisory_xact_lock`—never session-level locks.

---

## Secrets Management

Secrets are **never** stored in source control, `README.md`, or logs:
- `AUTH_TOKENS_JSON` maps bearer tokens to `{"identity", "company", "role"}` via environment variables / secret manager.
- Tokens are SHA-256 hashed in memory on startup ([`config.py`](src/synkpilot/config.py)) and never logged.
- Generate fresh local credentials into `.env` (gitignored):
  ```powershell
  uv run synkpilot-gen-creds --write-env .env
  ```

---

## Quickstart (Local Containers)

1. **Generate local demo credentials**:
   ```powershell
   uv run synkpilot-gen-creds --write-env .env
   ```
2. **Start Postgres, run migrations, and launch the API**:
   ```powershell
   docker compose up --build -d
   ```
3. **Verify readiness**:
   ```powershell
   curl.exe -fsS http://localhost:8000/readyz
   ```
4. **Replay the fixture (`fixtures/events.jsonl`)**:
   ```powershell
   uv run --env-file .env synkpilot-replay --base-url http://localhost:8000
   ```
   *(Line 12 `evt-010` intentionally returns `409`; the replay script logs it and continues.)*
5. **Query `POST /answers`** (using a reader token from `.env`):
   ```powershell
   curl.exe -s -X POST http://localhost:8000/answers `
     -H "Authorization: Bearer <ALDER_OPS_TOKEN>" `
     -H "Content-Type: application/json" `
     -d '{"supplier":"Kite Bearings","question":"What are the payment terms?"}'
   ```

---

## Neon Deployment & Migration Rehearsal

1. **Create a disposable Neon branch** for migration rehearsal:
   ```bash
   neonctl branches create --name rehearsal-0001
   ```
2. **Run migrations against the branch's direct URL**:
   ```bash
   DIRECT_DATABASE_URL="postgres://...@ep-...neon.tech/neondb?sslmode=require" uv run synkpilot-migrate
   ```
3. **Run the container against Neon's pooled URL (`-pooler`)**:
   ```bash
   docker run --rm -p 8000:8000 \
     -e DATABASE_URL="postgres://...@ep-...-pooler.neon.tech/neondb?sslmode=require" \
     -e DIRECT_DATABASE_URL="postgres://...@ep-...neon.tech/neondb?sslmode=require" \
     -e AUTH_TOKENS_JSON="..." \
     synkpilot:latest
   ```
4. **Smoke check**:
   ```bash
   curl -fsS http://localhost:8000/readyz
   ```
5. **Offline fallback**: `docker compose up --build -d` runs the identical container image and migration flow against local `postgres:16-alpine`.

### Render.com Deployment
- Configured via [`render.yaml`](render.yaml) using [`Dockerfile`](Dockerfile) (`autoDeploy: true` on `main`).
- On container startup, `synkpilot-migrate` runs against `DIRECT_DATABASE_URL` before `uvicorn synkpilot.app:app` binds to `0.0.0.0:$PORT`.
- Live service: `https://synkpilot.onrender.com` (`/`, `/docs`, `/healthz`, `/readyz`).

---

## Stopping a Bad Release Without Losing Newly Ingested Records

- **Never** run destructive down-migrations (`DROP TABLE`, `TRUNCATE`) in production.
- Keep SQL migrations strictly additive and backward-compatible with the prior app version.
- Roll back the application container/service revision to the last known-good image (or scale the bad deployment to zero). Committed rows in `documents` and `document_events` remain intact, and failed in-flight requests can be safely retried with the same `event_id`.

---

## Running Tests & Operations Note

```powershell
# Unit tests (no DB required)
.venv\Scripts\python.exe -m pytest tests/test_models.py -v

# Full integration + real multi-connection Postgres concurrency tests
$env:TEST_DATABASE_URL="postgresql://synkpilot:synkpilot@localhost:5432/synkpilot"
.venv\Scripts\python.exe -m pytest -v
```

See [`docs/OPERATIONS.md`](docs/OPERATIONS.md) for readiness checks, post-deploy error triage, customer answer verification, and key engineering trade-offs.
