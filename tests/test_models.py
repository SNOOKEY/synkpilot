"""Unit tests for request validation and canonical hashing."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from synkpilot.answers import UnsupportedQuestionError, normalize_question
from synkpilot.ingest import compute_hashes
from synkpilot.migrate import expected_migrations
from synkpilot.models import AnswerRequest, DocumentEventRequest


def test_upsert_validation_and_hash_order_invariance() -> None:
    ev1 = DocumentEventRequest.model_validate(
        {
            "event_id": "e1",
            "document_id": "d1",
            "revision": 1,
            "operation": "upsert",
            "supplier": "Kite Bearings",
            "visibility": "operations",
            "excerpt": "Payment terms: net 30 days.",
        }
    )
    ev2 = DocumentEventRequest.model_validate(
        {
            "excerpt": "Payment terms: net 30 days.",
            "visibility": "operations",
            "supplier": "Kite Bearings",
            "operation": "upsert",
            "revision": 1,
            "document_id": "d1",
            "event_id": "e1",
        }
    )
    assert compute_hashes(ev1) == compute_hashes(ev2)


def test_withdraw_rejects_upsert_fields_even_when_null() -> None:
    with pytest.raises(ValidationError):
        DocumentEventRequest.model_validate(
            {
                "event_id": "e1",
                "document_id": "d1",
                "revision": 2,
                "operation": "withdraw",
                "supplier": None,
            }
        )


def test_upsert_requires_all_business_fields() -> None:
    with pytest.raises(ValidationError):
        DocumentEventRequest.model_validate(
            {
                "event_id": "e1",
                "document_id": "d1",
                "revision": 1,
                "operation": "upsert",
                "supplier": "Kite Bearings",
                "visibility": "operations",
            }
        )


@pytest.mark.parametrize("bad_rev", [0, -1, True, "1", 1.5])
def test_rejects_invalid_revision(bad_rev: object) -> None:
    with pytest.raises(ValidationError):
        DocumentEventRequest.model_validate(
            {
                "event_id": "e1",
                "document_id": "d1",
                "revision": bad_rev,
                "operation": "withdraw",
            }
        )


def test_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        DocumentEventRequest.model_validate(
            {
                "event_id": "e1",
                "document_id": "d1",
                "revision": 1,
                "operation": "withdraw",
                "company": "Alder",
            }
        )
    with pytest.raises(ValidationError):
        AnswerRequest.model_validate(
            {
                "supplier": "Kite Bearings",
                "question": "What are the payment terms?",
                "extra": 123,
            }
        )


def test_question_normalization() -> None:
    assert normalize_question("  what are the PAYMENT terms?  ") == "what are the payment terms?"
    with pytest.raises(UnsupportedQuestionError):
        normalize_question("Who is the supplier contact?")


def test_expected_migrations_non_empty() -> None:
    assert "0001_init.sql" in expected_migrations()
