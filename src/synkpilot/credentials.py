"""Generate demo credentials for the two pilot companies (Alder and Birch)."""

from __future__ import annotations

import argparse
import json
import secrets
from pathlib import Path

DEMO_IDENTITIES = [
    {"identity": "alder_feed", "company": "Alder", "role": "feed"},
    {"identity": "birch_feed", "company": "Birch", "role": "feed"},
    {"identity": "alder_ops", "company": "Alder", "role": "operations"},
    {"identity": "alder_finance", "company": "Alder", "role": "finance"},
    {"identity": "birch_ops", "company": "Birch", "role": "operations"},
    {"identity": "birch_finance", "company": "Birch", "role": "finance"},
]


def generate_token_map() -> dict[str, dict[str, str]]:
    """Create a fresh mapping of random bearer tokens to demo identities."""
    return {f"sp_{secrets.token_urlsafe(24)}": dict(spec) for spec in DEMO_IDENTITIES}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate random demo bearer credentials for SynkPilot."
    )
    parser.add_argument(
        "--write-env",
        type=Path,
        default=None,
        help="Optional path to .env file to create/update with AUTH_TOKENS_JSON.",
    )
    parser.add_argument(
        "--database-url",
        default="postgresql://synkpilot:synkpilot@localhost:5432/synkpilot",
        help="DATABASE_URL to write when creating a new .env file.",
    )
    args = parser.parse_args()

    token_map = generate_token_map()
    serialized = json.dumps(token_map, separators=(",", ":"))

    if args.write_env is not None:
        env_path: Path = args.write_env
        if env_path.exists():
            lines = [
                line
                for line in env_path.read_text(encoding="utf-8").splitlines()
                if not line.startswith("AUTH_TOKENS_JSON=")
            ]
        else:
            lines = [
                f"DATABASE_URL={args.database_url}",
                f"DIRECT_DATABASE_URL={args.database_url}",
            ]
        lines.append(f"AUTH_TOKENS_JSON={serialized}")
        env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Wrote {len(token_map)} generated credentials to {env_path}")
    else:
        print(serialized)


if __name__ == "__main__":
    main()
