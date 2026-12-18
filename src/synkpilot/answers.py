"""Evidence-backed procurement payment-terms Q&A."""

from __future__ import annotations

import re

import psycopg

from synkpilot.config import Role
from synkpilot.models import AnswerResponse, Citation

SUPPORTED_QUESTION = "what are the payment terms?"
_PAYMENT_TERM_RE = re.compile(r"^Payment terms: net ([1-9]\d*) days\.$")


class UnsupportedQuestionError(Exception):
    """Raised when a question is outside the supported structured prompt."""


def normalize_question(question: str) -> str:
    """Validate and normalize the incoming question."""
    normalized = question.strip().lower()
    if normalized != SUPPORTED_QUESTION:
        raise UnsupportedQuestionError(
            "Unsupported question. Expected: 'What are the payment terms?'"
        )
    return normalized


def answer_payment_terms(
    conn: psycopg.Connection,
    company_id: str,
    role: Role,
    supplier: str,
    question: str,
) -> AnswerResponse:
    """Answer payment terms for a supplier using only visible, non-withdrawn latest revisions."""
    normalize_question(question)
    supplier_norm = supplier.strip().lower()
    allowed_visibilities = ["operations", "finance"] if role == "finance" else ["operations"]

    rows = conn.execute(
        """
        SELECT document_id, latest_revision, excerpt
        FROM documents
        WHERE company_id = %s
          AND supplier_norm = %s
          AND operation = 'upsert'
          AND visibility = ANY(%s)
        ORDER BY document_id ASC
        """,
        (company_id, supplier_norm, allowed_visibilities),
    ).fetchall()

    citations: list[Citation] = []
    distinct_terms: set[int] = set()

    for row in rows:
        excerpt: str = row["excerpt"]
        for line in excerpt.splitlines():
            match = _PAYMENT_TERM_RE.fullmatch(line)
            if match:
                distinct_terms.add(int(match.group(1)))
                citations.append(
                    Citation(
                        document_id=row["document_id"],
                        revision=row["latest_revision"],
                        line=line,
                    )
                )

    if not citations:
        return AnswerResponse(status="insufficient_evidence", net_days=None, citations=[])

    if len(distinct_terms) == 1:
        return AnswerResponse(
            status="answered",
            net_days=next(iter(distinct_terms)),
            citations=citations,
        )

    return AnswerResponse(
        status="conflicting_evidence",
        net_days=None,
        citations=citations,
    )
