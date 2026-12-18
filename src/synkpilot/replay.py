"""Replay an events.jsonl fixture against POST /events in file order."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import httpx


def _load_feed_tokens(raw_json: str) -> dict[str, str]:
    """Return {feed_identity: bearer_token} from AUTH_TOKENS_JSON."""
    data = json.loads(raw_json)
    feed_tokens: dict[str, str] = {}
    for token, meta in data.items():
        if isinstance(meta, dict) and meta.get("role") == "feed":
            identity = meta.get("identity")
            if isinstance(identity, str):
                feed_tokens[identity] = token
    return feed_tokens


def replay_fixture(
    base_url: str,
    fixture_path: Path,
    feed_tokens: dict[str, str],
    timeout_seconds: float = 15.0,
) -> int:
    """Replay every line in fixture_path. Returns count of unexpected errors."""
    unexpected_errors = 0
    url = f"{base_url.rstrip('/')}/events"

    with httpx.Client(timeout=timeout_seconds) as client:
        for line_no, raw_line in enumerate(
            fixture_path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            if not raw_line.strip():
                continue
            record = json.loads(raw_line)
            feed = record["feed"]
            event = record["event"]
            token = feed_tokens.get(feed)
            if not token:
                print(f"[line {line_no}] ERROR: no feed token configured for '{feed}'")
                unexpected_errors += 1
                continue

            resp = client.post(
                url,
                json=event,
                headers={"Authorization": f"Bearer {token}"},
            )
            if 200 <= resp.status_code < 300:
                body = resp.json()
                print(
                    f"[line {line_no}] feed={feed} event_id={event['event_id']} "
                    f"http={resp.status_code} status={body.get('status')}"
                )
            elif resp.status_code == 409:
                print(
                    f"[line {line_no}] feed={feed} event_id={event['event_id']} "
                    f"http=409 conflict (expected for conflicting revision)"
                )
            else:
                print(
                    f"[line {line_no}] feed={feed} event_id={event['event_id']} "
                    f"http={resp.status_code} UNEXPECTED: {resp.text}"
                )
                unexpected_errors += 1

    return unexpected_errors


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay events.jsonl against SynkPilot.")
    parser.add_argument(
        "--base-url",
        default=os.environ.get("SYNKPILOT_URL", "http://localhost:8000"),
        help="Base URL of the SynkPilot API.",
    )
    parser.add_argument(
        "--fixture",
        type=Path,
        default=Path("fixtures/events.jsonl"),
        help="Path to events.jsonl fixture.",
    )
    parser.add_argument(
        "--tokens-json",
        default=os.environ.get("AUTH_TOKENS_JSON", ""),
        help="JSON token map (defaults to AUTH_TOKENS_JSON env var).",
    )
    args = parser.parse_args()
    if not args.tokens_json.strip():
        raise SystemExit("Error: AUTH_TOKENS_JSON env var or --tokens-json is required.")

    feed_tokens = _load_feed_tokens(args.tokens_json)
    errors = replay_fixture(args.base_url, args.fixture, feed_tokens)
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
