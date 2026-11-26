"""
Capture real frontend fixtures from the running FastAPI application.

The script boots the app through ``TestClient`` (as a context manager, so the
lifespan preload hooks run) and writes the responses used by the Vite frontend
and its design documents:

* ``topics.json``          - ``GET /api/topics``
* ``healthz.json``         - ``GET /healthz``
* ``map_meta.json``        - ``n``, ``version``, key names, and 3 sample rows
                             from ``GET /api/map`` (never the full map)
* ``chat_*.sse``           - exact raw SSE response bodies for four scenarios

Run from the repository root:

    .\\.venv\\Scripts\\python.exe scripts/capture_fixtures.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

FIXTURES_DIR = ROOT_DIR / "frontend" / "fixtures"

CHAT_REQUESTS: List[Dict[str, Any]] = [
    {
        "filename": "chat_sputnik.sse",
        "payload": {"message": "What was Sputnik 1?"},
    },
    {
        "filename": "chat_refusal_offtopic.sse",
        "payload": {"message": "How do I write a Python script to reverse a list?"},
    },
    {
        "filename": "chat_refusal_invented.sse",
        "payload": {"message": "What did the Soviet Luna 47 mission discover?"},
    },
    {
        "filename": "chat_filtered.sse",
        "payload": {
            "message": "What was Sputnik 1?",
            "filters": {"category": "missions"},
            "year_min": 1950,
            "year_max": 1960,
        },
    },
]


def write_json(filename: str, payload: Any) -> None:
    path = FIXTURES_DIR / filename
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {path.relative_to(ROOT_DIR)} ({path.stat().st_size} bytes)")


def write_text(filename: str, text: str) -> None:
    path = FIXTURES_DIR / filename
    path.write_text(text, encoding="utf-8", newline="")
    print(f"wrote {path.relative_to(ROOT_DIR)} ({path.stat().st_size} bytes)")


def build_map_meta(map_payload: Dict[str, Any]) -> Dict[str, Any]:
    """Slice the columnar map down to its shape plus three readable rows."""
    titles = map_payload.get("titles", [])
    sample_rows = []
    for idx in range(min(3, int(map_payload.get("n", 0)))):
        title_idx = map_payload["title_idx"][idx]
        sample_rows.append(
            {
                "index": idx,
                "x": map_payload["x"][idx],
                "y": map_payload["y"][idx],
                "z": map_payload["z"][idx],
                "title_idx": title_idx,
                "title": titles[title_idx] if 0 <= title_idx < len(titles) else None,
                "category": map_payload["category"][idx],
                "agency": map_payload["agency"][idx],
                "year": map_payload["year"][idx],
            }
        )

    return {
        "version": map_payload.get("version"),
        "n": map_payload.get("n"),
        "keys": sorted(map_payload.keys()),
        "sample_rows": sample_rows,
    }


def main() -> int:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)

    with TestClient(app) as client:
        topics_resp = client.get("/api/topics")
        topics_resp.raise_for_status()
        write_json("topics.json", topics_resp.json())

        health_resp = client.get("/healthz")
        health_resp.raise_for_status()
        write_json("healthz.json", health_resp.json())

        map_resp = client.get("/api/map")
        map_resp.raise_for_status()
        write_json("map_meta.json", build_map_meta(map_resp.json()))

        for scenario in CHAT_REQUESTS:
            response = client.post("/api/chat", json=scenario["payload"])
            response.raise_for_status()
            write_text(scenario["filename"], response.text)

    print(f"\nFixtures written to {FIXTURES_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
