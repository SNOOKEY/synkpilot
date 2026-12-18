-- 0001_init.sql: Initial schema for SynkPilot document ingestion and procurement Q&A.

CREATE TABLE IF NOT EXISTS documents (
    company_id      TEXT NOT NULL,
    document_id     TEXT NOT NULL,
    latest_revision INTEGER NOT NULL CHECK (latest_revision > 0),
    operation       TEXT NOT NULL CHECK (operation IN ('upsert', 'withdraw')),
    supplier        TEXT,
    supplier_norm   TEXT,
    visibility      TEXT CHECK (visibility IN ('operations', 'finance')),
    excerpt         TEXT,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (company_id, document_id),
    CONSTRAINT documents_upsert_fields_chk CHECK (
        (operation = 'upsert' AND supplier IS NOT NULL AND supplier_norm IS NOT NULL AND visibility IS NOT NULL AND excerpt IS NOT NULL)
        OR
        (operation = 'withdraw' AND supplier IS NULL AND supplier_norm IS NULL AND visibility IS NULL AND excerpt IS NULL)
    )
);

CREATE INDEX IF NOT EXISTS idx_documents_company_supplier_vis
    ON documents (company_id, supplier_norm, visibility)
    WHERE operation = 'upsert';

CREATE TABLE IF NOT EXISTS document_events (
    company_id      TEXT NOT NULL,
    event_id        TEXT NOT NULL,
    document_id     TEXT NOT NULL,
    revision        INTEGER NOT NULL CHECK (revision > 0),
    operation       TEXT NOT NULL CHECK (operation IN ('upsert', 'withdraw')),
    supplier        TEXT,
    visibility      TEXT CHECK (visibility IN ('operations', 'finance')),
    excerpt         TEXT,
    payload_hash    TEXT NOT NULL,
    business_hash   TEXT NOT NULL,
    outcome         TEXT NOT NULL CHECK (outcome IN ('applied', 'stale', 'duplicate_revision')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (company_id, event_id)
);

CREATE INDEX IF NOT EXISTS idx_document_events_doc_rev
    ON document_events (company_id, document_id, revision);
