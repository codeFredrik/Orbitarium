"""
Unit tests for Orbitarium RAG components:
- BGE query prefixing
- Hybrid retrieval, RRF scoring, and year filtering
- Cross-Encoder reranking, per-article caps, and relevance gating
- Prompt construction & guardrail detection
"""

import pytest
from app.rag.embed import BGE_QUERY_PREFIX
from app.rag.retrieve import HybridRetriever, tokenize, year_passes
from app.rag.rerank import RerankerService, sigmoid
from app.rag.generate import (
    GenerationService,
    is_clearly_off_topic,
    query_cache,
)
from app.rag.prompts import format_context


def test_bge_query_prefix():
    """Verify BGE query prefix is formatted correctly."""
    query = "What was Sputnik 1?"
    expected = (
        "Represent this sentence for searching relevant passages: "
        "What was Sputnik 1?"
    )
    assert BGE_QUERY_PREFIX + query == expected


def test_tokenize():
    """Verify tokenizer extracts alphanumeric words and downcases."""
    text = "In 1957, Sputnik 1 became the first artificial satellite!"
    tokens = tokenize(text)
    assert "1957" in tokens
    assert "sputnik" in tokens
    assert "first" in tokens
    assert "artificial" in tokens
    assert "satellite" in tokens


def test_sigmoid():
    """Verify sigmoid mathematical correctness."""
    assert pytest.approx(sigmoid(0.0), 0.001) == 0.5
    assert sigmoid(2.0) > 0.8
    assert sigmoid(-2.0) < 0.2


def test_off_topic_detector():
    """Verify off-topic non-astronomy queries are recognized."""
    assert is_clearly_off_topic("How do I write python code to reverse a list?") is True
    assert is_clearly_off_topic("What is the recipe to bake a chocolate cake?") is True
    assert is_clearly_off_topic("Who won the super bowl?") is True
    # Astronomy queries should not be flagged
    assert is_clearly_off_topic("What was Sputnik 1?") is False
    assert is_clearly_off_topic("How does the James Webb Space Telescope work?") is False


def test_format_context():
    """Verify context formatting includes citation indices and facet metadata."""
    chunks = [
        {
            "citation_id": 1,
            "title": "Sputnik 1",
            "section": "Launch",
            "category": "missions",
            "agency": "soviet_russian",
            "text": "Sputnik 1 was the first artificial Earth satellite.",
        },
        {
            "citation_id": 2,
            "title": "Apollo 11",
            "section": "Landing",
            "category": "missions",
            "agency": "nasa",
            "text": "Apollo 11 landed humans on the Moon in 1969.",
        },
    ]
    formatted = format_context(chunks)
    assert (
        "[1] Title: Sputnik 1 | Section: Launch | Context: missions, soviet_russian"
        in formatted
    )
    assert (
        "[2] Title: Apollo 11 | Section: Landing | Context: missions, nasa"
        in formatted
    )
    assert "Sputnik 1 was the first artificial Earth satellite." in formatted


def test_year_filter_keeps_null_and_drops_out_of_range():
    """Year rule: null years pass; dated chunks must fall inside the range."""
    assert year_passes({"year": None}, "year", 1950, 1960) is True
    assert year_passes({}, "year", 1950, 1960) is True
    assert year_passes({"year": 1957}, "year", 1950, 1960) is True
    assert year_passes({"year": 1950}, "year", 1950, 1960) is True
    assert year_passes({"year": 1960}, "year", 1950, 1960) is True
    assert year_passes({"year": 1930}, "year", 1950, 1960) is False
    assert year_passes({"year": 1970}, "year", 1950, 1960) is False
    # Only one bound is allowed.
    assert year_passes({"year": 1930}, "year", year_min=1950) is False
    assert year_passes({"year": 1930}, "year", year_max=1960) is True


def test_hybrid_retriever_smoke():
    """Verify hybrid retrieval returns chunks with valid metadata."""
    retriever = HybridRetriever.get_instance()
    results = retriever.retrieve("Sputnik 1 first artificial satellite", top_k=5)
    assert len(results) > 0
    first = results[0]
    assert "title" in first
    assert "section" in first
    assert "text" in first
    assert "category" in first
    assert "agency" in first
    assert "rrf_score" in first


def test_hybrid_retriever_year_filter():
    """Year filtering keeps null-year chunks and drops out-of-range ones."""
    retriever = HybridRetriever.get_instance()
    results = retriever.retrieve(
        "Sputnik 1", top_k=5, year_min=1950, year_max=1960
    )
    assert len(results) > 0
    for chunk in results:
        year = chunk.get("year")
        assert year is None or 1950 <= year <= 1960


def test_reranker_smoke():
    """Verify cross-encoder reranks and gates relevance."""
    reranker = RerankerService.get_instance()
    candidates = [
        {
            "title": "Sputnik 1",
            "section": "Launch",
            "text": "Sputnik 1 was the first artificial satellite, launched in 1957.",
        },
        {
            "title": "Baking",
            "section": "Pastry",
            "text": "Mix sugar with butter until creamy.",
        },
    ]
    top_chunks, is_relevant, top_score = reranker.rerank(
        query="What was Sputnik 1?",
        candidates=candidates,
        top_k=2,
    )
    assert len(top_chunks) == 2
    assert top_chunks[0]["title"] == "Sputnik 1"
    assert top_chunks[0]["citation_id"] == 1
    assert is_relevant is True


@pytest.mark.asyncio
async def test_cache_hit_emits_sources_before_tokens():
    """Cached answers must re-announce their stored sources before any token."""
    cache_key = "what was sputnik 1?|category=missions|None|None"
    await query_cache.put(
        cache_key,
        {
            "text": "Sputnik 1 was the first artificial satellite.",
            "sources": [],
            "source_payload": [{"id": 1, "chunk_id": 4, "title": "Sputnik 1"}],
            "model": "test-model",
        },
    )

    events = []
    try:
        async for event in GenerationService().stream_chat(
            user_query="What was Sputnik 1?",
            context_chunks=[
                {"citation_id": 1, "title": "Sputnik 1", "rerank_score": 0.9}
            ],
            chat_history=[],
            is_grounded=True,
            filters={"category": "missions"},
        ):
            events.append(event)
    finally:
        query_cache.cache.pop(cache_key, None)

    names = [event["event"] for event in events]
    assert "sources" in names
    assert "token" in names
    assert names.index("sources") < names.index("token")
    sources_event = events[names.index("sources")]
    assert sources_event["data"][0]["title"] == "Sputnik 1"


def test_reranker_caps_chunks_per_article():
    """At most N chunks sharing a title survive before the final top-k cut."""
    reranker = RerankerService.get_instance()
    candidates = [
        {
            "title": "Sputnik 1",
            "section": f"Section {i}",
            "text": f"Sputnik 1 detail number {i} about its launch and orbit.",
        }
        for i in range(5)
    ] + [
        {
            "title": "Apollo 11",
            "section": "Landing",
            "text": "Apollo 11 landed humans on the Moon in 1969.",
        }
    ]

    top_chunks, is_relevant, _ = reranker.rerank(
        query="What was Sputnik 1?",
        candidates=candidates,
        top_k=4,
        max_chunks_per_article=2,
    )

    assert is_relevant is True
    sputnik_count = sum(1 for c in top_chunks if c["title"] == "Sputnik 1")
    assert sputnik_count <= 2
    assert len(top_chunks) <= 4
