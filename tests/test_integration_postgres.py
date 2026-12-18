"""Integration and concurrency tests against a real Postgres database."""

from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

from synkpilot.app import create_app
from synkpilot.config import Principal, Settings, hash_token
from synkpilot.ingest import ConflictError, ingest_event
from synkpilot.migrate import apply_migrations
from synkpilot.models import DocumentEventRequest

FIXTURE_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "events.jsonl"

TEST_TOKENS = {
    "tok-alder-feed": Principal(identity="alder_feed", company="Alder", role="feed"),
    "tok-birch-feed": Principal(identity="birch_feed", company="Birch", role="feed"),
    "tok-alder-ops": Principal(identity="alder_ops", company="Alder", role="operations"),
    "tok-alder-fin": Principal(identity="alder_finance", company="Alder", role="finance"),
    "tok-birch-ops": Principal(identity="birch_ops", company="Birch", role="operations"),
    "tok-birch-fin": Principal(identity="birch_finance", company="Birch", role="finance"),
}

FEED_LABEL_TO_TOKEN = {
    "alder_feed": "tok-alder-feed",
    "birch_feed": "tok-birch-feed",
}


def _get_test_db_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL or DATABASE_URL to run Postgres integration tests.")
    return url


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def db_url() -> str:
    url = _get_test_db_url()
    apply_migrations(url)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("TRUNCATE TABLE document_events, documents")
    return url


@pytest.fixture()
def client(db_url: str):
    settings = Settings(
        database_url=db_url,
        direct_database_url=db_url,
        token_hashes={hash_token(k): v for k, v in TEST_TOKENS.items()},
        pool_min_size=1,
        pool_max_size=6,
    )
    app = create_app(settings=settings)
    with TestClient(app) as tc:
        yield tc


def test_fixture_replay_and_answers(client: TestClient) -> None:
    lines = [
        json.loads(line)
        for line in FIXTURE_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    observed: list[tuple[int, str | None]] = []
    for item in lines:
        token = FEED_LABEL_TO_TOKEN[item["feed"]]
        resp = client.post("/events", json=item["event"], headers=_auth(token))
        status_label = resp.json().get("status") if resp.status_code < 300 else None
        observed.append((resp.status_code, status_label))

    assert observed == [
        (200, "applied"),            # 1: alder evt-001 rev 1
        (200, "applied"),            # 2: birch evt-001 rev 1
        (200, "applied"),            # 3: alder evt-002 rev 3 (finance)
        (200, "stale"),              # 4: alder evt-003 rev 2 (stale)
        (200, "retry"),              # 5: alder evt-002 retry
        (200, "duplicate_revision"), # 6: alder evt-004 rev 2 same business fields
        (200, "applied"),            # 7: alder evt-005 terms-02 rev 1
        (200, "applied"),            # 8: alder evt-006 terms-03 rev 4 withdraw
        (200, "stale"),              # 9: alder evt-007 terms-03 rev 3 stale
        (200, "applied"),            # 10: alder evt-008 terms-04 rev 1
        (200, "applied"),            # 11: alder evt-009 terms-05 rev 2 (finance)
        (409, None),                 # 12: alder evt-010 rev 2 conflicting business fields
    ]

    # Alder Operations: terms-01 is finance-only at rev 3 (must not fall back to rev 1/2),
    # so only terms-02 (net 30) is visible.
    r_alder_ops = client.post(
        "/answers",
        json={"supplier": "  kite bearings  ", "question": "What are the payment terms?"},
        headers=_auth("tok-alder-ops"),
    )
    assert r_alder_ops.status_code == 200
    assert r_alder_ops.json() == {
        "status": "answered",
        "net_days": 30,
        "citations": [
            {
                "document_id": "terms-02",
                "revision": 1,
                "line": "Payment terms: net 30 days.",
            }
        ],
    }

    # Alder Finance sees both terms-01 (net 45) and terms-02 (net 30) -> conflicting_evidence.
    r_alder_fin = client.post(
        "/answers",
        json={"supplier": "Kite Bearings", "question": "what are the payment terms?"},
        headers=_auth("tok-alder-fin"),
    )
    assert r_alder_fin.status_code == 200
    assert r_alder_fin.json() == {
        "status": "conflicting_evidence",
        "net_days": None,
        "citations": [
            {"document_id": "terms-01", "revision": 3, "line": "Payment terms: net 45 days."},
            {"document_id": "terms-02", "revision": 1, "line": "Payment terms: net 30 days."},
        ],
    }

    # Birch Operations & Finance see Birch's terms-01 (net 90) only.
    for tok in ("tok-birch-ops", "tok-birch-fin"):
        r_birch = client.post(
            "/answers",
            json={"supplier": "Kite Bearings", "question": "What are the payment terms?"},
            headers=_auth(tok),
        )
        assert r_birch.status_code == 200
        assert r_birch.json() == {
            "status": "answered",
            "net_days": 90,
            "citations": [
                {"document_id": "terms-01", "revision": 1, "line": "Payment terms: net 90 days."}
            ],
        }

    # Finch Metals was withdrawn at rev 4; stale rev 3 must not resurrect it.
    r_finch = client.post(
        "/answers",
        json={"supplier": "Finch Metals", "question": "What are the payment terms?"},
        headers=_auth("tok-alder-fin"),
    )
    assert r_finch.status_code == 200
    assert r_finch.json() == {
        "status": "insufficient_evidence",
        "net_days": None,
        "citations": [],
    }

    # Cedar Components has non-matching text ("10 days ago").
    r_cedar = client.post(
        "/answers",
        json={"supplier": "Cedar Components", "question": "What are the payment terms?"},
        headers=_auth("tok-alder-ops"),
    )
    assert r_cedar.status_code == 200
    assert r_cedar.json() == {
        "status": "insufficient_evidence",
        "net_days": None,
        "citations": [],
    }

    # Wren Plastics is finance-only: operations gets identical shape to absent supplier.
    r_wren_ops = client.post(
        "/answers",
        json={"supplier": "Wren Plastics", "question": "What are the payment terms?"},
        headers=_auth("tok-alder-ops"),
    )
    r_absent = client.post(
        "/answers",
        json={"supplier": "Nonexistent Supplier", "question": "What are the payment terms?"},
        headers=_auth("tok-alder-ops"),
    )
    assert r_wren_ops.status_code == 200
    assert r_wren_ops.json() == r_absent.json() == {
        "status": "insufficient_evidence",
        "net_days": None,
        "citations": [],
    }

    r_wren_fin = client.post(
        "/answers",
        json={"supplier": "Wren Plastics", "question": "What are the payment terms?"},
        headers=_auth("tok-alder-fin"),
    )
    assert r_wren_fin.status_code == 200
    assert r_wren_fin.json() == {
        "status": "answered",
        "net_days": 75,
        "citations": [
            {"document_id": "terms-05", "revision": 2, "line": "Payment terms: net 75 days."}
        ],
    }


def test_withdrawal_stale_and_restore(client: TestClient) -> None:
    # Withdraw at rev 5
    r1 = client.post(
        "/events",
        json={"event_id": "w-1", "document_id": "doc-x", "revision": 5, "operation": "withdraw"},
        headers=_auth("tok-alder-feed"),
    )
    assert r1.status_code == 200 and r1.json()["status"] == "applied"

    # Delayed rev 4 upsert is stale and must not restore
    r2 = client.post(
        "/events",
        json={
            "event_id": "w-2",
            "document_id": "doc-x",
            "revision": 4,
            "operation": "upsert",
            "supplier": "Oak Logistics",
            "visibility": "operations",
            "excerpt": "Payment terms: net 15 days.",
        },
        headers=_auth("tok-alder-feed"),
    )
    assert r2.status_code == 200 and r2.json()["status"] == "stale"

    ans_before = client.post(
        "/answers",
        json={"supplier": "Oak Logistics", "question": "What are the payment terms?"},
        headers=_auth("tok-alder-ops"),
    )
    assert ans_before.json()["status"] == "insufficient_evidence"

    # Higher rev 6 upsert restores the document
    r3 = client.post(
        "/events",
        json={
            "event_id": "w-3",
            "document_id": "doc-x",
            "revision": 6,
            "operation": "upsert",
            "supplier": "Oak Logistics",
            "visibility": "operations",
            "excerpt": "Payment terms: net 45 days.",
        },
        headers=_auth("tok-alder-feed"),
    )
    assert r3.status_code == 200 and r3.json()["status"] == "applied"

    ans_after = client.post(
        "/answers",
        json={"supplier": "Oak Logistics", "question": "What are the payment terms?"},
        headers=_auth("tok-alder-ops"),
    )
    assert ans_after.json() == {
        "status": "answered",
        "net_days": 45,
        "citations": [
            {"document_id": "doc-x", "revision": 6, "line": "Payment terms: net 45 days."}
        ],
    }


def test_retries_and_conflicts(client: TestClient) -> None:
    base = {
        "event_id": "r-1",
        "document_id": "doc-r",
        "revision": 2,
        "operation": "upsert",
        "supplier": "Pine Corp",
        "visibility": "operations",
        "excerpt": "Payment terms: net 30 days.",
    }
    assert client.post("/events", json=base, headers=_auth("tok-alder-feed")).json()["status"] == "applied"

    # Retry with same event_id and payload
    assert client.post("/events", json=base, headers=_auth("tok-alder-feed")).json()["status"] == "retry"

    # Same event_id with changed excerpt -> 409
    mutated = {**base, "excerpt": "Payment terms: net 60 days."}
    assert client.post("/events", json=mutated, headers=_auth("tok-alder-feed")).status_code == 409

    # New event_id with same (document_id, revision) and same business fields -> duplicate_revision
    dup_rev = {**base, "event_id": "r-2"}
    assert (
        client.post("/events", json=dup_rev, headers=_auth("tok-alder-feed")).json()["status"]
        == "duplicate_revision"
    )

    # New event_id with same (document_id, revision) and different business fields -> 409
    conflicting_rev = {**base, "event_id": "r-3", "visibility": "finance"}
    assert (
        client.post("/events", json=conflicting_rev, headers=_auth("tok-alder-feed")).status_code
        == 409
    )


def test_auth_and_company_isolation(client: TestClient) -> None:
    # Unauthenticated
    assert client.post("/events", json={}).status_code == 401
    assert client.post("/answers", json={}).status_code == 401

    # Reader cannot ingest events
    assert (
        client.post(
            "/events",
            json={"event_id": "x", "document_id": "d", "revision": 1, "operation": "withdraw"},
            headers=_auth("tok-alder-ops"),
        ).status_code
        == 403
    )

    # Feed cannot query answers
    assert (
        client.post(
            "/answers",
            json={"supplier": "Kite Bearings", "question": "What are the payment terms?"},
            headers=_auth("tok-alder-feed"),
        ).status_code
        == 403
    )

    # Unsupported question -> 400
    assert (
        client.post(
            "/answers",
            json={"supplier": "Kite Bearings", "question": "What is the address?"},
            headers=_auth("tok-alder-ops"),
        ).status_code
        == 400
    )


def test_concurrent_ingestion_preserves_dedup_and_highest_revision(db_url: str) -> None:
    """Issue concurrent requests across separate real Postgres connections."""

    def _run_event(payload: dict) -> str:
        ev = DocumentEventRequest.model_validate(payload)
        with psycopg.connect(db_url, row_factory=dict_row, autocommit=False) as conn:
            try:
                return ingest_event(conn, "Alder", ev)
            except ConflictError:
                return "conflict_409"

    # 1. Race out-of-order revisions 1..5 simultaneously on doc-race
    revisions = [3, 1, 5, 2, 4]
    events = [
        {
            "event_id": f"race-rev-{rev}",
            "document_id": "doc-race",
            "revision": rev,
            "operation": "upsert",
            "supplier": "Race Supplier",
            "visibility": "operations",
            "excerpt": f"Payment terms: net {rev * 10} days.",
        }
        for rev in revisions
    ]
    with ThreadPoolExecutor(max_workers=5) as pool:
        outcomes_revs = list(pool.map(_run_event, events))

    assert all(o in ("applied", "stale") for o in outcomes_revs)
    assert "applied" in outcomes_revs

    # 2. Race identical retries of event_id race-dup-1 simultaneously
    dup_payload = {
        "event_id": "race-dup-1",
        "document_id": "doc-race-dup",
        "revision": 1,
        "operation": "upsert",
        "supplier": "Dup Supplier",
        "visibility": "operations",
        "excerpt": "Payment terms: net 30 days.",
    }
    with ThreadPoolExecutor(max_workers=4) as pool:
        outcomes_dups = list(pool.map(_run_event, [dup_payload] * 4))

    assert outcomes_dups.count("applied") == 1
    assert outcomes_dups.count("retry") == 3

    # 3. Race two different event_ids on the same (document_id, revision) with conflicting terms
    c1 = {
        "event_id": "race-conflict-a",
        "document_id": "doc-race-conflict",
        "revision": 1,
        "operation": "upsert",
        "supplier": "Conflict Supplier",
        "visibility": "operations",
        "excerpt": "Payment terms: net 30 days.",
    }
    c2 = {
        "event_id": "race-conflict-b",
        "document_id": "doc-race-conflict",
        "revision": 1,
        "operation": "upsert",
        "supplier": "Conflict Supplier",
        "visibility": "operations",
        "excerpt": "Payment terms: net 45 days.",
    }
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes_conflict = list(pool.map(_run_event, [c1, c2]))

    assert sorted(outcomes_conflict) == ["applied", "conflict_409"]

    # Verify final DB state for doc-race: revision 5 MUST be the current state
    with psycopg.connect(db_url, row_factory=dict_row) as conn:
        doc = conn.execute(
            "SELECT latest_revision, excerpt FROM documents WHERE company_id = 'Alder' AND document_id = 'doc-race'"
        ).fetchone()
        assert doc is not None
        assert doc["latest_revision"] == 5
        assert doc["excerpt"] == "Payment terms: net 50 days."
