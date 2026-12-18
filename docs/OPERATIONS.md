# SynkPilot Operations Note

## 1. Checking Readiness
- **Liveness**: `GET /healthz` returns `200 {"status": "ok"}` when the FastAPI process is serving.
- **Readiness**: `GET /readyz` executes `SELECT 1` and verifies every `*.sql` file in `migrations/` is recorded in `schema_migrations`. It returns `200 {"status": "ready"}`, or `503` if Postgres is unreachable or migrations are pending.

## 2. Diagnosing Repeated Errors After a Deploy
- **Repeated `503` on `/readyz`**: Check whether `synkpilot-migrate` ran against `DIRECT_DATABASE_URL` before traffic shifted, or whether `DATABASE_URL` (pooled) is reachable with `sslmode=require`.
- **Repeated `5xx` on `/events` or `/answers`**: Inspect structured application logs (`event_ingested`, `answer_served`, `Readiness database check failed`). Logs record `company`, `identity`, `document_id`, `revision`, and `outcome`—never bearer tokens or document excerpts.
- **Repeated `409` on `/events`**: Indicates the upstream feed is reusing an `event_id` with a changed payload, or sending a new `event_id` for an already-recorded `(document_id, revision)` with different business fields. Compare the incoming `event_id` / `(document_id, revision)` against `document_events` for that `company_id`.
- **Repeated `401` / `403`**: Verify `AUTH_TOKENS_JSON` is populated in the deployment environment and that feed vs. reader roles match the endpoint.

## 3. Helping a Customer Verify an Answer
1. Ask the customer for the `citations` array returned by `POST /answers` (`document_id`, `revision`, `line`) and their reader role (`operations` vs. `finance`).
2. Confirm in `documents` (scoped by `company_id`) that `latest_revision` matches the cited `revision` and `operation = 'upsert'`.
3. If the customer expects a document that did not appear (`insufficient_evidence` or missing citation):
   - Check whether the document's `latest_revision` has `operation = 'withdraw'` (withdrawals block older revisions from surfacing).
   - Check whether the document's `latest_revision` has `visibility = 'finance'` while the user queried with an `operations` credential (restricted latest revisions never fall back to older `operations` revisions).
   - Check whether the excerpt line literally matches `Payment terms: net N days.` with a positive integer `N`.

## 4. Implementation Decision & Catching Mistakes
- **Key implementation decision**: Used `pg_advisory_xact_lock(hashtext(company_id), hashtext(document_id))` combined with `prepare_threshold=None` instead of `SERIALIZABLE` retry loops or session-level locks. This serializes concurrent out-of-order updates per document without failing under Neon's PgBouncer transaction pooling.
- **Test that catches subtle mistakes**: `test_concurrent_ingestion_preserves_dedup_and_highest_revision` (in `tests/test_integration_postgres.py`) spawns separate real Postgres connections in parallel to race out-of-order revisions (`1..5`), duplicate `event_id` retries, and conflicting revisions, verifying that `latest_revision = 5` always wins and conflicts return `409`. Additionally, `test_fixture_replay_and_answers` specifically verifies that `alder_ops` does not fall back to `terms-01` rev 1/2 when rev 3 is `finance`-only.

## 5. Known Gaps & Next Priority
- **Known gaps**:
  - Live Neon cloud deployment and `neonctl` branch rehearsal were not executed from this local workspace (no Neon API key/account configured here); verified locally with Postgres 16 containers instead.
  - `POST /answers` only supports `"What are the payment terms?"` and exact-line `Payment terms: net N days.` extraction.
- **Next priority**: Provision the Neon project + pooled/direct endpoints in the target sandbox, run `synkpilot-migrate` and `synkpilot-replay`, and add automated CI running `pytest` against a live Postgres service container.
