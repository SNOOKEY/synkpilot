"""FastAPI application entrypoint for SynkPilot."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request, status
from psycopg_pool import PoolClosed, PoolTimeout, TooManyRequests

from synkpilot.answers import UnsupportedQuestionError, answer_payment_terms
from synkpilot.auth import require_feed, require_reader
from synkpilot.config import Principal, Settings, load_settings
from synkpilot.db import create_pool
from synkpilot.ingest import ConflictError, ingest_event
from synkpilot.migrate import expected_migrations, list_applied_migrations
from synkpilot.models import (
    AnswerRequest,
    AnswerResponse,
    DocumentEventRequest,
    DocumentEventResponse,
)

logger = logging.getLogger("synkpilot")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct the FastAPI app with managed Postgres connection pool."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        resolved = settings or load_settings()
        logging.basicConfig(
            level=getattr(logging, resolved.log_level, logging.INFO),
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )
        app.state.settings = resolved
        app.state.pool = create_pool(resolved)
        try:
            yield
        finally:
            app.state.pool.close()

    app = FastAPI(
        title="SynkPilot",
        version="0.1.0",
        description="Procurement payment-terms ingestion and evidence-backed Q&A service.",
        lifespan=lifespan,
    )

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    def readyz(request: Request) -> dict[str, str]:
        try:
            with request.app.state.pool.connection() as conn:
                conn.execute("SELECT 1").fetchone()
                applied = list_applied_migrations(conn)
        except (psycopg.Error, PoolClosed, PoolTimeout, TooManyRequests) as exc:
            logger.warning("Readiness database check failed: %s", type(exc).__name__)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database unavailable",
            ) from None

        missing = expected_migrations() - applied
        if missing:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Pending migrations: {sorted(missing)}",
            )
        return {"status": "ready"}

    @app.post("/events", response_model=DocumentEventResponse)
    def post_event(
        payload: DocumentEventRequest,
        request: Request,
        principal: Annotated[Principal, Depends(require_feed)],
    ) -> DocumentEventResponse:
        try:
            with request.app.state.pool.connection() as conn:
                outcome = ingest_event(conn, principal.company, payload)
        except ConflictError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(exc),
            ) from None

        logger.info(
            "event_ingested company=%s identity=%s document_id=%s revision=%s outcome=%s",
            principal.company,
            principal.identity,
            payload.document_id,
            payload.revision,
            outcome,
        )
        return DocumentEventResponse(
            status=outcome,
            event_id=payload.event_id,
            document_id=payload.document_id,
            revision=payload.revision,
        )

    @app.post("/answers", response_model=AnswerResponse)
    def post_answer(
        payload: AnswerRequest,
        request: Request,
        principal: Annotated[Principal, Depends(require_reader)],
    ) -> AnswerResponse:
        try:
            with request.app.state.pool.connection() as conn:
                result = answer_payment_terms(
                    conn=conn,
                    company_id=principal.company,
                    role=principal.role,
                    supplier=payload.supplier,
                    question=payload.question,
                )
        except UnsupportedQuestionError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from None

        logger.info(
            "answer_served company=%s identity=%s role=%s status=%s citations=%d",
            principal.company,
            principal.identity,
            principal.role,
            result.status,
            len(result.citations),
        )
        return result

    return app


app = create_app()
