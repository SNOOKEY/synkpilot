"""Versioned SQL migration runner using a direct Postgres connection."""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row


def _resolve_default_migrations_dir() -> Path:
    env_dir = os.environ.get("SYNKPILOT_MIGRATIONS_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    for candidate in (
        Path.cwd() / "migrations",
        Path(__file__).resolve().parents[2] / "migrations",
    ):
        if candidate.is_dir():
            return candidate
    return Path.cwd() / "migrations"


DEFAULT_MIGRATIONS_DIR = _resolve_default_migrations_dir()


def _ensure_migrations_table(conn: psycopg.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version     TEXT PRIMARY KEY,
            checksum    TEXT NOT NULL,
            applied_at  TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )


def apply_migrations(
    database_url: str,
    migrations_dir: Path = DEFAULT_MIGRATIONS_DIR,
) -> list[str]:
    """Apply all pending *.sql migrations in lexical order and return applied versions."""
    sql_files = sorted(migrations_dir.glob("*.sql"))
    if not sql_files:
        raise RuntimeError(f"No migration files found in {migrations_dir}")
    applied: list[str] = []

    with psycopg.connect(database_url, row_factory=dict_row, autocommit=False) as conn:
        with conn.transaction():
            _ensure_migrations_table(conn)
            rows = conn.execute(
                "SELECT version, checksum FROM schema_migrations ORDER BY version"
            ).fetchall()
            existing = {row["version"]: row["checksum"] for row in rows}

        for path in sql_files:
            version = path.name
            sql = path.read_text(encoding="utf-8")
            checksum = hashlib.sha256(sql.encode("utf-8")).hexdigest()

            if version in existing:
                if existing[version] != checksum:
                    raise RuntimeError(
                        f"Checksum mismatch for already-applied migration {version}"
                    )
                continue

            with conn.transaction():
                conn.execute(sql)
                conn.execute(
                    "INSERT INTO schema_migrations (version, checksum) VALUES (%s, %s)",
                    (version, checksum),
                )
            applied.append(version)

    return applied


def list_applied_migrations(conn: psycopg.Connection) -> set[str]:
    """Return the set of applied migration filenames, or empty set if table missing."""
    row = conn.execute(
        "SELECT to_regclass('public.schema_migrations') AS tbl"
    ).fetchone()
    if not row or row["tbl"] is None:
        return set()
    rows = conn.execute("SELECT version FROM schema_migrations").fetchall()
    return {r["version"] for r in rows}


def expected_migrations(migrations_dir: Path = DEFAULT_MIGRATIONS_DIR) -> set[str]:
    """Return expected migration filenames from disk."""
    files = {p.name for p in migrations_dir.glob("*.sql")}
    if not files:
        raise RuntimeError(f"No migration files found in {migrations_dir}")
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SynkPilot SQL migrations.")
    parser.add_argument(
        "--database-url",
        default=os.environ.get("DIRECT_DATABASE_URL") or os.environ.get("DATABASE_URL"),
        help="Direct Postgres connection string (defaults to DIRECT_DATABASE_URL or DATABASE_URL).",
    )
    parser.add_argument(
        "--migrations-dir",
        type=Path,
        default=DEFAULT_MIGRATIONS_DIR,
        help="Path to SQL migrations directory.",
    )
    args = parser.parse_args()
    if not args.database_url:
        raise SystemExit("Error: DIRECT_DATABASE_URL or DATABASE_URL must be set.")

    applied = apply_migrations(args.database_url, args.migrations_dir)
    if applied:
        print(f"Applied migrations: {', '.join(applied)}")
    else:
        print("No pending migrations.")


if __name__ == "__main__":
    main()
