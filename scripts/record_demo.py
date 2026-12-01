"""
Record the demo-mode transcripts that let the Orbitarium frontend run with no
backend at all.

The script boots the FastAPI app through ``TestClient`` as a context manager
(so lifespan startup preloads the RAG models, exactly like
``scripts/capture_fixtures.py``) and posts each starter question to
``/api/chat``. Responses are parsed into ordered ``{event, data}`` lists with
the shared parser in ``scripts/demo_validation.py`` and saved as:

* ``frontend/public/demo/q01.json .. q08.json`` - grounded answers
* ``frontend/public/demo/r01.json .. r02.json`` - refusals
* ``frontend/public/demo/index.json``           - manifest of the recordings
* ``frontend/public/data/map.json``             - copy of the 3D star map
* ``frontend/public/data/topics.json``          - ``GET /api/topics`` snapshot

Each recording is validated before it is written; a failed recording is
reported and skipped, and the process exits non-zero at the end.

Run from the repository root (this makes live Gemini calls):

    .\\.venv\\Scripts\\python.exe scripts/record_demo.py --delay 8
    .\\.venv\\Scripts\\python.exe scripts/record_demo.py --only q03,q05
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.domain import get_domain  # noqa: E402
from app.main import app  # noqa: E402
from scripts.demo_validation import (  # noqa: E402
    ANSWER_KIND,
    REFUSAL_KIND,
    answer_text,
    done_payload,
    normalise_model,
    parse_sse,
    sources_payload,
    token_count,
    validate_recording,
)

PUBLIC_DIR = ROOT_DIR / "frontend" / "public"
DATA_OUT_DIR = PUBLIC_DIR / "data"
DEFAULT_OUT_DIR = PUBLIC_DIR / "demo"

# Refusal scenarios: one clearly off-topic question and one fabricated
# mission designator that the entity check must reject.
REFUSAL_QUESTIONS: List[Dict[str, str]] = [
    {
        "id": "r01",
        "question": "Who invented the iPhone?",
        "kind": REFUSAL_KIND,
        "category": "",
        "agency": "",
    },
    {
        "id": "r02",
        "question": (
            "What did the Soviet Luna 47 mission discover on the far side of the Moon?"
        ),
        "kind": REFUSAL_KIND,
        "category": "",
        "agency": "",
    },
]


def build_questions() -> List[Dict[str, str]]:
    """Return the eight starter questions plus the two refusal scenarios."""
    questions: List[Dict[str, str]] = []
    for index, starter in enumerate(
        get_domain().starter_questions_as_dicts(), start=1
    ):
        questions.append(
            {
                "id": f"q{index:02d}",
                "question": starter["question"],
                "kind": ANSWER_KIND,
                "category": starter.get("category") or "",
                "agency": starter.get("agency") or "",
            }
        )
    questions.extend(dict(item) for item in REFUSAL_QUESTIONS)
    return questions


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Record demo-mode SSE transcripts from the live backend."
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=8.0,
        help="Seconds to wait between requests (default: 8; the API allows 9/min).",
    )
    parser.add_argument(
        "--only",
        default="",
        help="Comma-separated recording ids to re-record, e.g. q03,q05.",
    )
    parser.add_argument(
        "--out-dir",
        default=str(Path("frontend") / "public" / "demo"),
        help="Recording directory (default: frontend/public/demo).",
    )
    return parser.parse_args(argv)


def resolve_out_dir(raw: str) -> Path:
    out_dir = Path(raw)
    return out_dir if out_dir.is_absolute() else ROOT_DIR / out_dir


def select_questions(
    questions: List[Dict[str, str]], only: str
) -> List[Dict[str, str]]:
    """Filter the canonical question list by the --only ids, preserving order."""
    wanted = [part.strip() for part in (only or "").split(",") if part.strip()]
    if not wanted:
        return questions

    known = {question["id"] for question in questions}
    unknown = [recording_id for recording_id in wanted if recording_id not in known]
    if unknown:
        raise SystemExit(f"Unknown recording id(s): {', '.join(unknown)}")

    wanted_set = set(wanted)
    return [q for q in questions if q["id"] in wanted_set]


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def record_question(
    client: TestClient, question: Dict[str, str], delay: float, first: bool
) -> Dict[str, Any]:
    """POST one question and shape the SSE transcript into a recording."""
    if not first and delay > 0:
        time.sleep(delay)

    response = client.post("/api/chat", json={"message": question["question"]})
    response.raise_for_status()

    events = parse_sse(response.text)
    done = done_payload(events)

    return {
        "id": question["id"],
        "question": question["question"],
        "kind": question["kind"],
        "category": question["category"],
        "agency": question["agency"],
        "status": done.get("status", ""),
        "model": done.get("model", ""),
        "answer": answer_text(events),
        "sources": sources_payload(events),
        "events": events,
    }


def write_static_data(client: TestClient) -> None:
    """Write the map and topics snapshots the frontend uses without a backend."""
    DATA_OUT_DIR.mkdir(parents=True, exist_ok=True)

    map_source = settings.DATA_DIR / "map.json"
    if not map_source.is_file():
        raise SystemExit(
            f"Missing {map_source}. Generate it first with `python scripts/build_map.py`."
        )
    shutil.copyfile(map_source, DATA_OUT_DIR / "map.json")
    print(f"wrote {(DATA_OUT_DIR / 'map.json').relative_to(ROOT_DIR)}")

    topics_response = client.get("/api/topics")
    topics_response.raise_for_status()
    write_json(DATA_OUT_DIR / "topics.json", topics_response.json())
    print(f"wrote {(DATA_OUT_DIR / 'topics.json').relative_to(ROOT_DIR)}")


def index_entry(question: Dict[str, str]) -> Dict[str, str]:
    return {
        "id": question["id"],
        "question": question["question"],
        "kind": question["kind"],
        "category": question["category"],
        "agency": question["agency"],
    }


def build_index(
    questions: List[Dict[str, str]],
    written: List[Dict[str, Any]],
    existing: Dict[str, Any],
    use_existing: bool,
) -> Dict[str, Any]:
    """Build the manifest, merging with an existing index under --only."""
    written_ids = {recording["id"] for recording in written}
    existing_entries = {
        entry.get("id"): entry
        for entry in (existing.get("questions") or [])
        if isinstance(entry, dict) and entry.get("id")
    }

    entries: List[Dict[str, str]] = []
    seen: set = set()
    for question in questions:
        question_id = question["id"]
        if question_id in written_ids:
            entries.append(index_entry(question))
        elif use_existing and question_id in existing_entries:
            entries.append(existing_entries[question_id])
        else:
            continue
        seen.add(question_id)

    if use_existing:
        for question_id, entry in existing_entries.items():
            if question_id not in seen:
                entries.append(entry)
                seen.add(question_id)

    model = ""
    for recording in written:
        if recording["kind"] == ANSWER_KIND and recording.get("model"):
            model = normalise_model(recording["model"])
            break
    if not model and use_existing:
        model = str(existing.get("model") or "")
    if not model:
        model = settings.GEMINI_MODEL

    return {
        "version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": model,
        "questions": entries,
    }


def print_summary(
    attempts: List[Tuple[Dict[str, Any], List[str]]]
) -> None:
    print("\nRecordings:")
    for recording, problems in attempts:
        label = recording["id"]
        if recording["kind"] == REFUSAL_KIND:
            label += " (refusal)"
        status = recording.get("status") or "missing"
        titles = " | ".join(
            str(source.get("title", "")) for source in recording.get("sources") or []
        )
        print(
            f"  {label}: status={status}, sources={len(recording.get('sources') or [])}, "
            f"tokens={token_count(recording['events'])}, "
            f"answer_length={len(recording.get('answer') or '')}"
        )
        print(f"    titles: {titles or '(none)'}")
        if problems:
            print(f"    NOT SAVED: {'; '.join(problems)}")

    print("\nAnswers:")
    for recording, problems in attempts:
        print(f"\n--- {recording['id']} ---")
        if problems:
            print(f"[not saved: {'; '.join(problems)}]")
        print(recording.get("answer") or "")

    total = sum(
        path.stat().st_size for path in PUBLIC_DIR.rglob("*") if path.is_file()
    )
    print(f"\nfrontend/public total size: {total} bytes")


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    out_dir = resolve_out_dir(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    questions = build_questions()
    selected = select_questions(questions, args.only)
    use_existing = bool(args.only)

    index_path = out_dir / "index.json"
    existing: Dict[str, Any] = {}
    if use_existing and index_path.is_file():
        try:
            existing = json.loads(index_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing = {}

    attempts: List[Tuple[Dict[str, Any], List[str]]] = []
    written: List[Dict[str, Any]] = []

    with TestClient(app) as client:
        write_static_data(client)

        for position, question in enumerate(selected):
            recording = record_question(
                client, question, args.delay, first=(position == 0)
            )
            problems = validate_recording(recording)
            attempts.append((recording, problems))

            if problems:
                print(
                    f"{question['id']}: not saved - {'; '.join(problems)}",
                    file=sys.stderr,
                )
                continue

            write_json(out_dir / f"{question['id']}.json", recording)
            written.append(recording)
            recording_path = out_dir / f"{question['id']}.json"
            print(f"wrote {recording_path.relative_to(ROOT_DIR)}")

    index = build_index(questions, written, existing, use_existing)
    write_json(index_path, index)
    print(f"wrote {index_path.relative_to(ROOT_DIR)}")

    print_summary(attempts)
    return 1 if any(problems for _, problems in attempts) else 0


if __name__ == "__main__":
    raise SystemExit(main())
