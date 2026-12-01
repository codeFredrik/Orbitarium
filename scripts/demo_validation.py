"""
Shared SSE parsing and demo-recording validation.

Both ``scripts/record_demo.py`` (which writes ``frontend/public/demo/*.json``)
and ``tests/test_demo_data.py`` (which verifies them) import these helpers, so
the acceptance rules for a recording live in exactly one place.

The SSE wire format is produced by ``GenerationService.stream_chat`` and
serialised in ``app/main.py`` as ``event: <name>\\ndata: <json>\\n\\n``.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

# Every saved recording must carry these keys (see scripts/record_demo.py).
RECORDING_KEYS = (
    "id",
    "question",
    "kind",
    "category",
    "agency",
    "status",
    "model",
    "answer",
    "sources",
    "events",
)

ANSWER_KIND = "answer"
REFUSAL_KIND = "refusal"

# Statuses the backend emits when it declines to answer.
REFUSAL_STATUSES = frozenset({"refused_off_topic", "ungrounded_rejected"})

# Models that mean the answer did not come from the live model.
DEGRADED_MODELS = frozenset(
    {
        "offline-dev-mode",
        "archive-fallback",
        "guardrail",
        "relevance-gate",
        "entity-check",
        "rest",
    }
)

GREETING_PREFIXES = ("welcome", "greetings", "hello")

MIN_SOURCES = 2
MIN_ANSWER_CHARS = 120

_CITATION_RE = re.compile(r"\[(\d+)\]")
_CACHED_SUFFIX = " (cached)"


def parse_sse(text: str) -> List[Dict[str, Any]]:
    """Parse an SSE response body into an ordered list of ``{event, data}``."""
    events: List[Dict[str, Any]] = []
    pending_event = "message"
    data_lines: List[str] = []

    def flush() -> None:
        nonlocal pending_event, data_lines
        if data_lines:
            raw = "\n".join(data_lines)
            try:
                data: Any = json.loads(raw)
            except json.JSONDecodeError:
                data = {"text": raw}
            events.append({"event": pending_event, "data": data})
        pending_event = "message"
        data_lines = []

    for line in text.splitlines():
        if not line.strip():
            flush()
        elif line.startswith("event:"):
            pending_event = line[len("event:") :].strip()
        elif line.startswith("data:"):
            data_lines.append(line[len("data:") :].lstrip())
    flush()
    return events


def answer_text(events: List[Dict[str, Any]]) -> str:
    """Concatenate the streamed token fragments into the full answer."""
    parts: List[str] = []
    for event in events:
        if event.get("event") != "token":
            continue
        data = event.get("data") or {}
        parts.append(str(data.get("text", "")))
    return "".join(parts)


def token_count(events: List[Dict[str, Any]]) -> int:
    """Number of token events in a transcript."""
    return sum(1 for event in events if event.get("event") == "token")


def sources_payload(events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Return the payload of the first ``sources`` event, or an empty list."""
    for event in events:
        if event.get("event") == "sources":
            data = event.get("data")
            return list(data) if isinstance(data, list) else []
    return []


def done_payload(events: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Return the payload of the last ``done`` event, or an empty dict."""
    for event in reversed(events):
        if event.get("event") == "done":
            data = event.get("data")
            return dict(data) if isinstance(data, dict) else {}
    return {}


def normalise_model(model: Optional[str]) -> str:
    """Strip the LRU-cache marker so comparisons see the real model name."""
    if not model:
        return ""
    return str(model).replace(_CACHED_SUFFIX, "").strip()


def cited_numbers(answer: str) -> List[int]:
    """Return the distinct citation numbers used in a markdown answer."""
    seen: List[int] = []
    for match in _CITATION_RE.finditer(answer or ""):
        number = int(match.group(1))
        if number not in seen:
            seen.append(number)
    return seen


def starts_with_greeting(answer: str) -> bool:
    """True when the answer opens with a greeting the persona must avoid."""
    return (answer or "").lstrip().lower().startswith(GREETING_PREFIXES)


def validate_answer_recording(recording: Dict[str, Any]) -> List[str]:
    """Return the reasons an answer-kind recording is unusable (empty = ok)."""
    problems: List[str] = []

    status = recording.get("status")
    if status != "success":
        problems.append(f"status is {status!r}, expected 'success'")

    model = normalise_model(recording.get("model"))
    if not model:
        problems.append("model is missing")
    elif model.lower() in DEGRADED_MODELS:
        problems.append(f"model {model!r} is an offline/degraded fallback")

    sources = recording.get("sources") or []
    if len(sources) < MIN_SOURCES:
        problems.append(
            f"only {len(sources)} source(s); need at least {MIN_SOURCES}"
        )

    answer = recording.get("answer") or ""
    if len(answer) < MIN_ANSWER_CHARS:
        problems.append(
            f"answer is {len(answer)} chars; need at least {MIN_ANSWER_CHARS}"
        )

    cited = cited_numbers(answer)
    if not cited:
        problems.append("answer contains no [n] citation")

    out_of_range = sorted(n for n in cited if n < 1 or n > len(sources))
    if out_of_range:
        problems.append(
            f"citations {out_of_range} do not map to {len(sources)} source(s)"
        )

    if starts_with_greeting(answer):
        problems.append("answer opens with a greeting")

    return problems


def validate_refusal_recording(recording: Dict[str, Any]) -> List[str]:
    """Return the reasons a refusal-kind recording is unusable (empty = ok)."""
    problems: List[str] = []

    status = recording.get("status")
    if status not in REFUSAL_STATUSES:
        problems.append(
            f"status is {status!r}; expected one of {sorted(REFUSAL_STATUSES)}"
        )

    sources = recording.get("sources") or []
    if sources:
        problems.append(f"refusal recording carries {len(sources)} source(s)")

    return problems


def validate_recording(recording: Dict[str, Any]) -> List[str]:
    """Validate a recording by its kind; returns a list of failure reasons."""
    kind = recording.get("kind")
    if kind == ANSWER_KIND:
        return validate_answer_recording(recording)
    if kind == REFUSAL_KIND:
        return validate_refusal_recording(recording)
    return [f"unknown kind {kind!r}"]
