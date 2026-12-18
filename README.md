# SynkPilot

Internal pilot service for procurement payment-terms ingestion and evidence-backed Q&A, built with Python, FastAPI, `psycopg` (v3), and PostgreSQL / Neon.

## Architecture Overview

- **`POST /events`** (authenticated `feed` role): Atomically ingests one document event per request (`upsert` or `withdraw`), enforcing:
  - Company isolation derived strictly from the bearer token (never from request body).
  - Revision ordering: higher revisions update `documents`; older revisions are recorded in `document_events` as `stale` without altering current state. Withdrawals at the highest revision leave a marker so delayed older upserts cannot resurrect the document, while a subsequent higher-revision upsert restores it.
  - Deduplication & conflict detection:
    - Same `event_id` + identical payload (key-order insensitive) -> `200 {"status": "retry"}`.
    - Same `event_id` + changed payload -> `409 Conflict`.
    - New `event_id` + same `(company_id, document_id, revision)` + same business fields -> `200 {"status": "duplicate_revision"}`.
    - New `event_id` + same `(company_id, document_id, revision)` + different business fields -> `409 Conflict` (even if the revision is already stale).
- **`POST /answers`** (authenticated `operations` or `finance` role): Answers `"What are the payment terms?"` (case- and whitespace-insensitive) for a supplier (case-insensitive exact match after trimming) using only the latest revision of visible, non-withdrawn documents:
  - `operations` sees only `visibility = 'operations'`.
  - `finance` sees both `operations` and `finance`.
  - Extracts exact lines matching `Payment terms: net N days.` (`N` positive integer).
  - Returns `answered` (with `net_days` and `citations`), `insufficient_evidence` (identical shape whether absent or restricted), or `conflicting_evidence` (when visible latest revisions disagree).
- **`GET /healthz`** & **`GET /readyz`**: Liveness and DB+migration readiness probes.

## Database Connections & Transaction Design

- **`DIRECT_DATABASE_URL`** (Neon direct endpoint, **without** `-pooler`): Used by `synkpilot-migrate` to apply versioned SQL migrations in `migrations/` (`0001_init.sql`, tracked in `schema_migrations` with SHA-256 checksums).
- **`DATABASE_URL`** (Neon pooled endpoint **with** `-pooler`, or local Postgres): Used by the FastAPI service via `psycopg_pool.ConnectionPool`.
- **No session state dependency**:
  - `db.py` sets `prepare_threshold=None` so server-side prepared statements are disabled on PgBouncer transaction pooling.
  - `ingest.py` uses `pg_advisory_xact_lock(hashtext(company_id), hashtext(document_id))` (transaction-scoped, automatically released at `COMMIT`/`ROLLBACK`) rather than session-level advisory locks.

## Secrets Management

Secrets are never stored in source control, `README.md`, or logs:
- `AUTH_TOKENS_JSON` maps bearer tokens to `{"identity", "company", "role"}` in the runtime environment (or secret manager).
- Tokens are SHA-256 hashed in memory on startup (`config.py`) and never logged.
- Generate local demo credentials into `.env` (gitignored):
  ```bash
  uv run synkpilot-gen-creds --write-env .env
  ```

## Quickstart (Local Containers)

1. Generate local demo credentials:
   ```bash
   uv run synkpilot-gen-creds --write-env .env
   ```
2. Start Postgres, run migrations, and launch the API:
   ```bash
   docker compose up --build -d
   ```
3. Verify readiness:
   ```bash
   curl -s http://localhost:8000/readyz
   ```
4. Replay the fixture (`fixtures/events.jsonl`):
   ```bash
   uv run --env-file .env synkpilot-replay --base-url http://localhost:8000
   ```
   Line 12 (`evt-010`) intentionally returns `409`; the replay script reports it and continues.

5. Query `POST /answers` (using a reader token from `.env`):
   ```bash
   curl -s -X POST http://localhost:8000/answers \
     -H "Authorization: Bearer <ALDER_OPS_TOKEN>" \
     -H "Content-Type: application/json" \
     -d '{"supplier":"Kite Bearings","question":"What are the payment terms?"}'
   ```

## Neon Deployment & Migration Rehearsal

1. **Create a disposable Neon branch** for migration rehearsal:
   ```bash
   neonctl branches create --name rehearsal-0001
   ```
2. **Run migrations against the branch's direct connection string**:
   ```bash
   DIRECT_DATABASE_URL="postgres://...@ep-...neon.tech/neondb?sslmode=require" uv run synkpilot-migrate
   ```
3. **Run the container** against Neon's **pooled** connection string (`-pooler`):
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
5. **Fallback if Neon/hosting is offline**: Use `docker compose up --build -d` with the local `postgres:16-alpine` service, which runs the exact same `synkpilot-migrate` and container image.

## Stopping a Bad Release Without Losing Newly Ingested Records

- **Never** run destructive down-migrations (`DROP TABLE`, `TRUNCATE`) on production.
- Keep SQL migrations strictly additive and backward-compatible with the previous app version.
- To halt a bad release: roll back the application container/service revision to the prior known-good image (or scale the bad deployment to zero). All rows committed to `documents` and `document_events` remain intact in Postgres, and any in-flight failed requests can be safely retried by the feed using the same `event_id`.

## Running Tests

```bash
# Unit tests (no DB required)
uv run pytest tests/test_models.py

# Full integration + real concurrent Postgres tests
TEST_DATABASE_URL="postgresql://synkpilot:synkpilot@localhost:5432/synkpilot" uv run pytest -v
```
