"""Database connection pool management."""

from __future__ import annotations

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from synkpilot.config import Settings


def create_pool(settings: Settings) -> ConnectionPool:
    """Create a psycopg ConnectionPool configured for Neon pooled or direct Postgres."""
    return ConnectionPool(
        conninfo=settings.database_url,
        min_size=settings.pool_min_size,
        max_size=settings.pool_max_size,
        kwargs={
            "row_factory": dict_row,
            "autocommit": False,
            # Keep prepared statements disabled when using PgBouncer / Neon transaction pooling.
            "prepare_threshold": None,
        },
        open=True,
    )
