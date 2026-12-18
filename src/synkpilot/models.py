"""Pydantic request and response models with strict input validation."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, StrictInt, StrictStr, field_validator, model_validator

Operation = Literal["upsert", "withdraw"]
Visibility = Literal["operations", "finance"]
EventOutcome = Literal["applied", "stale", "retry", "duplicate_revision"]
AnswerStatus = Literal["answered", "insufficient_evidence", "conflicting_evidence"]


class DocumentEventRequest(BaseModel):
    """Inbound document event payload for POST /events."""

    model_config = ConfigDict(extra="forbid")

    event_id: StrictStr
    document_id: StrictStr
    revision: StrictInt
    operation: Operation
    supplier: StrictStr | None = None
    visibility: Visibility | None = None
    excerpt: StrictStr | None = None

    @field_validator("event_id", "document_id")
    @classmethod
    def _non_empty_id(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must be a non-empty string")
        return value

    @field_validator("revision")
    @classmethod
    def _positive_revision(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("revision must be a positive integer")
        return value

    @model_validator(mode="after")
    def _validate_operation_fields(self) -> DocumentEventRequest:
        if self.operation == "upsert":
            if self.supplier is None or not self.supplier.strip():
                raise ValueError("supplier is required and must be non-empty on upsert")
            if self.visibility is None:
                raise ValueError("visibility is required on upsert")
            if self.excerpt is None:
                raise ValueError("excerpt is required on upsert")
        else:
            forbidden = self.model_fields_set & {"supplier", "visibility", "excerpt"}
            if forbidden:
                raise ValueError(
                    f"fields {sorted(forbidden)} must be omitted on withdraw"
                )
        return self


class DocumentEventResponse(BaseModel):
    """Machine-readable result for POST /events."""

    status: EventOutcome
    event_id: str
    document_id: str
    revision: int


class AnswerRequest(BaseModel):
    """Inbound procurement question payload for POST /answers."""

    model_config = ConfigDict(extra="forbid")

    supplier: StrictStr
    question: StrictStr

    @field_validator("supplier", "question")
    @classmethod
    def _non_empty_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must be a non-empty string")
        return value


class Citation(BaseModel):
    """Exact source reference for an extracted payment term line."""

    document_id: str
    revision: int
    line: str


class AnswerResponse(BaseModel):
    """Evidence-backed answer payload for POST /answers."""

    status: AnswerStatus
    net_days: int | None = None
    citations: list[Citation]
