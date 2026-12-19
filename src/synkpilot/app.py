"""FastAPI application entrypoint for SynkPilot."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import HTMLResponse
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

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def root() -> str:
        return """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <title>SynkPilot</title>
    <style>
      body { font-family: system-ui, sans-serif; background: #070b12; color: #f8fafc; margin: 0; padding: 48px 24px; }
      main { max-width: 720px; margin: 0 auto; background: #0f172a; border: 1px solid #1e293b; border-radius: 14px; padding: 32px; }
      h1 { margin: 0 0 8px; font-size: 28px; }
      p { color: #94a3b8; line-height: 1.5; }
      ul { line-height: 1.9; padding-left: 20px; }
      a { color: #22d3ee; text-decoration: none; }
      code { background: #1e293b; padding: 2px 6px; border-radius: 6px; }
    </style>
  </head>
  <body>
    <main>
      <h1>SynkPilot</h1>
      <p>Procurement payment-terms ingestion and evidence-backed Q&amp;A service.</p>
      <ul>
        <li><a href="/docs">Interactive API Docs (<code>/docs</code>)</a></li>
        <li><a href="/healthz">Liveness Probe (<code>/healthz</code>)</a></li>
        <li><a href="/readyz">Readiness Probe (<code>/readyz</code>)</a></li>
        <li><code>POST /events</code> — Ingest document events (Bearer feed token)</li>
        <li><code>POST /answers</code> — Query payment terms (Bearer reader token)</li>
      </ul>
    </main>
  </body>
</html>"""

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
