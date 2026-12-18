"""Atomic document event ingestion with deduplication, ordering, and conflict detection."""

from __future__ import annotations

import hashlib
import json

import psycopg

from synkpilot.models import DocumentEventRequest, EventOutcome


class ConflictError(Exception):
    """Raised when an event_id or (document_id, revision) conflicts with recorded history."""


def _canonical_hash(data: dict) -> str:
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def compute_hashes(event: DocumentEventRequest) -> tuple[str, str]:
    """Compute canonical (payload_hash, business_hash) for deduplication and conflict checks."""
    if event.operation == "upsert":
        business = {
            "operation": event.operation,
            "supplier": event.supplier,
            "visibility": event.visibility,
            "excerpt": event.excerpt,
        }
    else:
        business = {"operation": event.operation}

    payload = {
        "event_id": event.event_id,
        "document_id": event.document_id,
        "revision": event.revision,
        **business,
    }
    return _canonical_hash(payload), _canonical_hash(business)


def ingest_event(
    conn: psycopg.Connection,
    company_id: str,
    event: DocumentEventRequest,
) -> EventOutcome:
    """Atomically record an event and update document state if the revision is newer."""
    payload_hash, business_hash = compute_hashes(event)

    with conn.transaction():
        # Serialize concurrent transactions for the same (company_id, document_id).
        # pg_advisory_xact_lock is transaction-scoped, so it is safe with PgBouncer transaction pooling.
        conn.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(%s))",
            (company_id, event.document_id),
        )

        existing_event = conn.execute(
            """
            SELECT payload_hash
            FROM document_events
            WHERE company_id = %s AND event_id = %s
            """,
            (company_id, event.event_id),
        ).fetchone()

        if existing_event is not None:
            if existing_event["payload_hash"] == payload_hash:
                return "retry"
            raise ConflictError("event_id already recorded with different payload")

        existing_revision = conn.execute(
            """
            SELECT business_hash
            FROM document_events
            WHERE company_id = %s AND document_id = %s AND revision = %s
            LIMIT 1
            """,
            (company_id, event.document_id, event.revision),
        ).fetchone()

        if existing_revision is not None:
            if existing_revision["business_hash"] != business_hash:
                raise ConflictError(
                    "document revision already recorded with different business fields"
                )
            inserted = conn.execute(
                """
                INSERT INTO document_events (
                    company_id, event_id, document_id, revision, operation,
                    supplier, visibility, excerpt, payload_hash, business_hash, outcome
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'duplicate_revision')
                ON CONFLICT (company_id, event_id) DO NOTHING
                RETURNING event_id
                """,
                (
                    company_id,
                    event.event_id,
                    event.document_id,
                    event.revision,
                    event.operation,
                    event.supplier,
                    event.visibility,
                    event.excerpt,
                    payload_hash,
                    business_hash,
                ),
            ).fetchone()
            if inserted is None:
                raise ConflictError("event_id already recorded for a different document")
            return "duplicate_revision"

        current_doc = conn.execute(
            """
            SELECT latest_revision
            FROM documents
            WHERE company_id = %s AND document_id = %s
            FOR UPDATE
            """,
            (company_id, event.document_id),
        ).fetchone()

        if current_doc is None or event.revision > current_doc["latest_revision"]:
            outcome: EventOutcome = "applied"
            supplier_norm = event.supplier.strip().lower() if event.operation == "upsert" else None
            conn.execute(
                """
                INSERT INTO documents (
                    company_id, document_id, latest_revision, operation,
                    supplier, supplier_norm, visibility, excerpt, updated_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, now())
                ON CONFLICT (company_id, document_id) DO UPDATE SET
                    latest_revision = EXCLUDED.latest_revision,
                    operation       = EXCLUDED.operation,
                    supplier        = EXCLUDED.supplier,
                    supplier_norm   = EXCLUDED.supplier_norm,
                    visibility      = EXCLUDED.visibility,
                    excerpt         = EXCLUDED.excerpt,
                    updated_at      = now()
                """,
                (
                    company_id,
                    event.document_id,
                    event.revision,
                    event.operation,
                    event.supplier,
                    supplier_norm,
                    event.visibility,
                    event.excerpt,
                ),
            )
        else:
            outcome = "stale"

        inserted = conn.execute(
            """
            INSERT INTO document_events (
                company_id, event_id, document_id, revision, operation,
                supplier, visibility, excerpt, payload_hash, business_hash, outcome
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (company_id, event_id) DO NOTHING
            RETURNING event_id
            """,
            (
                company_id,
                event.event_id,
                event.document_id,
                event.revision,
                event.operation,
                event.supplier,
                event.visibility,
                event.excerpt,
                payload_hash,
                business_hash,
                outcome,
            ),
        ).fetchone()

        if inserted is None:
            # Cross-document event_id race: abort transaction so documents update rolls back.
            raise ConflictError("event_id already recorded for a different document")

        return outcome
