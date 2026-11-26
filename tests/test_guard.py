"""
Tests for the entity/designator guard and the degraded-offline fallback.

No network is used: the Gemini client is replaced with small fakes.
"""

from types import SimpleNamespace

import pytest

from app.config import settings
from app.domain import get_domain
from app.rag.generate import GenerationService, query_cache
from app.rag.guard import (
    designators_supported,
    extract_designators,
    normalize,
)
from app.rag.retrieve import HybridRetriever


# --------------------------------------------------------------------------- #
# Extraction
# --------------------------------------------------------------------------- #
SAMPLE_QUERIES = [
    ("What was Sputnik 1?", ["Sputnik 1"]),
    ("What did Chandrayaan-3 achieve?", ["Chandrayaan-3"]),
    ("What did Apollo 11 accomplish?", ["Apollo 11"]),
    ("What did Voyager 1 discover?", ["Voyager 1"]),
    ("What did Chang'e 6 return?", ["Chang'e 6"]),
    ("How did Kepler-99c form?", ["Kepler-99c"]),
    ("Describe the Vikram-2 lander.", ["Vikram-2"]),
    ("What happened to Luna 47?", ["Luna 47"]),
    ("In 1969, Apollo 11 landed on the Moon.", ["Apollo 11"]),
    ("What occurred on 23 August?", []),
]


@pytest.mark.parametrize("query, expected", SAMPLE_QUERIES)
def test_extract_designators(query, expected):
    assert extract_designators(query) == expected


def test_extract_designators_deduplicates_repeats():
    assert extract_designators("Compare Voyager 1 with Voyager 1.") == ["Voyager 1"]


def test_normalize_folds_separators():
    assert normalize("Chandrayaan-3") == "chandrayaan 3"
    assert normalize("Chang'e 6") == "chang e 6"
    assert normalize("  Luna   47  ") == "luna 47"


# --------------------------------------------------------------------------- #
# Support checks
# --------------------------------------------------------------------------- #
def _chunk(title: str, text: str) -> dict:
    return {"title": title, "text": text}


def test_luna_47_is_not_supported_by_luna_4():
    chunks = [_chunk("Luna 4", "Luna 4 was a Soviet lunar spacecraft.")]
    ok, missing = designators_supported("What did Luna 47 discover?", chunks)
    assert ok is False
    assert missing == ["Luna 47"]


def test_chandrayaan_3_matches_hyphenated_title():
    chunks = [_chunk("Chandrayaan-3", "Chandrayaan-3 landed near the south pole.")]
    ok, missing = designators_supported("What did Chandrayaan 3 achieve?", chunks)
    assert ok is True
    assert missing == []


def test_query_without_designator_always_passes():
    chunks = [_chunk("Sputnik 1", "Sputnik 1 was the first satellite.")]
    ok, missing = designators_supported("Why is the night sky dark?", chunks)
    assert ok is True
    assert missing == []


@pytest.mark.parametrize(
    "query",
    ["What was Sputnik 1?", "What did Chandrayaan-3 achieve?"],
)
def test_real_dev_questions_pass_against_retrieved_chunks(query):
    retriever = HybridRetriever.get_instance()
    chunks = retriever.retrieve(query, top_k=settings.TOP_K_RERANK)
    assert chunks, f"no chunks retrieved for {query!r}"

    ok, missing = designators_supported(query, chunks)
    assert ok is True, f"{missing} missing from retrieved titles: " + ", ".join(
        chunk.get("title", "") for chunk in chunks
    )


# --------------------------------------------------------------------------- #
# Pipeline wiring
# --------------------------------------------------------------------------- #
class _FailingCompletions:
    async def create(self, **kwargs):
        raise RuntimeError("429 quota exhausted")


class _FailingClient:
    def __init__(self):
        self.chat = SimpleNamespace(completions=_FailingCompletions())


class _SuccessCompletions:
    async def create(self, **kwargs):
        async def stream():
            yield SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        delta=SimpleNamespace(content="Supported by [1].")
                    )
                ]
            )

        return stream()


class _SuccessClient:
    def __init__(self):
        self.chat = SimpleNamespace(completions=_SuccessCompletions())


def _sputnik_chunks() -> list:
    return [
        {
            "id": 1,
            "citation_id": 1,
            "title": "Sputnik 1",
            "section": "Launch",
            "url": "https://example.test/sputnik",
            "category": "missions",
            "agency": "soviet_russian",
            "year": 1957,
            "text": (
                "Sputnik 1 was the first artificial satellite. "
                "It was launched in 1957. It orbited Earth."
            ),
            "rerank_score": 0.92,
        },
        {
            "id": 2,
            "citation_id": 2,
            "title": "Sputnik 1",
            "section": "Design",
            "url": "https://example.test/sputnik-design",
            "category": "missions",
            "agency": "soviet_russian",
            "year": 1957,
            "text": (
                "Sputnik 1 transmitted radio pulses. "
                "Its batteries lasted three weeks."
            ),
            "rerank_score": 0.81,
        },
    ]


async def _collect(service: GenerationService, query: str, chunks: list) -> list:
    query_cache.cache.clear()
    return [
        event
        async for event in service.stream_chat(
            user_query=query,
            context_chunks=chunks,
            chat_history=[],
            is_grounded=True,
        )
    ]


def _answer_text(events: list) -> str:
    return "".join(
        event["data"]["text"] for event in events if event["event"] == "token"
    )


def _done_event(events: list) -> dict:
    return next(event for event in events if event["event"] == "done")


@pytest.mark.asyncio
async def test_failing_client_degrades_to_archive_synthesis(monkeypatch):
    """Both models failing should stream cited archive passages, not service down."""
    monkeypatch.setenv("SPACE_ID", "test-space")  # force live path, not offline dev
    monkeypatch.setattr(GenerationService, "get_client", lambda self: _FailingClient())

    note = get_domain().degraded_note
    events = await _collect(
        GenerationService(), "What was Sputnik 1?", _sputnik_chunks()
    )
    answer = _answer_text(events)
    done = _done_event(events)

    assert done["data"]["status"] == "degraded_offline"
    assert answer.startswith(note)
    assert "[1]" in answer and "[2]" in answer
    assert done["data"]["sources"], "degraded answer must keep its sources"


@pytest.mark.asyncio
async def test_entity_check_refuses_missing_designator(monkeypatch, capsys):
    """An invented designator is refused even when generation could succeed."""
    monkeypatch.setenv("SPACE_ID", "test-space")
    monkeypatch.setattr(GenerationService, "get_client", lambda self: _SuccessClient())

    events = await _collect(
        GenerationService(), "What did Luna 47 discover?", _sputnik_chunks()
    )
    done = _done_event(events)

    assert done["data"]["status"] == "ungrounded_rejected"
    assert done["data"]["model"] == "entity-check"
    assert "Luna 47" in capsys.readouterr().out


@pytest.mark.asyncio
async def test_entity_check_disabled_skips_the_guard(monkeypatch):
    """ENTITY_CHECK_ENABLED=false lets the query reach generation."""
    monkeypatch.setenv("SPACE_ID", "test-space")
    monkeypatch.setattr(settings, "ENTITY_CHECK_ENABLED", False)
    monkeypatch.setattr(GenerationService, "get_client", lambda self: _SuccessClient())

    events = await _collect(
        GenerationService(), "What did Luna 47 discover?", _sputnik_chunks()
    )
    done = _done_event(events)

    assert done["data"]["status"] == "success"
    assert "Supported by [1]." in _answer_text(events)
