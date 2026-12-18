"""Application configuration loaded from environment variables."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from typing import Literal

Role = Literal["feed", "operations", "finance"]


@dataclass(frozen=True)
class Principal:
    """Authenticated caller identity, company scope, and role."""

    identity: str
    company: str
    role: Role


@dataclass(frozen=True)
class Settings:
    """Runtime settings for the SynkPilot service."""

    database_url: str
    direct_database_url: str
    token_hashes: dict[str, Principal]
    pool_min_size: int = 1
    pool_max_size: int = 10
    log_level: str = "INFO"


def hash_token(token: str) -> str:
    """Return a SHA-256 hex digest for a bearer token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def parse_auth_tokens(raw_json: str) -> dict[str, Principal]:
    """Parse AUTH_TOKENS_JSON into a map of token SHA-256 hash -> Principal."""
    if not raw_json.strip():
        return {}
    data = json.loads(raw_json)
    if not isinstance(data, dict):
        raise TypeError("AUTH_TOKENS_JSON must be a JSON object")

    result: dict[str, Principal] = {}
    for token, meta in data.items():
        if not isinstance(token, str) or not token:
            raise ValueError("Token keys in AUTH_TOKENS_JSON must be non-empty strings")
        if not isinstance(meta, dict):
            raise TypeError(f"Metadata for token {token[:4]}... must be an object")
        identity = meta.get("identity")
        company = meta.get("company")
        role = meta.get("role")
        if not isinstance(identity, str) or not identity.strip():
            raise ValueError("Each token entry must define a non-empty 'identity'")
        if not isinstance(company, str) or not company.strip():
            raise ValueError("Each token entry must define a non-empty 'company'")
        if role not in ("feed", "operations", "finance"):
            raise ValueError("Each token entry 'role' must be feed, operations, or finance")
        result[hash_token(token)] = Principal(
            identity=identity.strip(),
            company=company.strip(),
            role=role,
        )
    return result


def load_settings() -> Settings:
    """Load settings from process environment variables."""
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        raise RuntimeError("DATABASE_URL environment variable is required")
    direct_database_url = os.environ.get("DIRECT_DATABASE_URL", "").strip() or database_url
    raw_tokens = os.environ.get("AUTH_TOKENS_JSON", "{}")
    token_hashes = parse_auth_tokens(raw_tokens)
    pool_min = int(os.environ.get("DB_POOL_MIN_SIZE", "1"))
    pool_max = int(os.environ.get("DB_POOL_MAX_SIZE", "10"))
    log_level = os.environ.get("LOG_LEVEL", "INFO").upper()

    return Settings(
        database_url=database_url,
        direct_database_url=direct_database_url,
        token_hashes=token_hashes,
        pool_min_size=pool_min,
        pool_max_size=pool_max,
        log_level=log_level,
    )
