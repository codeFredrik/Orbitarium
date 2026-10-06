"""
Unit tests for Chronicle RAG components:
- BGE query prefixing
- Hybrid retrieval & RRF scoring
- Cross-Encoder reranking & relevance gating
- Prompt construction & guardrail detection
"""

import pytest
import numpy as np
from app.rag.embed import BGE_QUERY_PREFIX, EmbeddingService
from app.rag.retrieve import HybridRetriever, tokenize
from app.rag.rerank import RerankerService, sigmoid
from app.rag.generate import is_clearly_off_topic
from app.rag.prompts import (
    format_context,
    build_chat_messages,
    OFF_TOPIC_REFUSAL_TEXT,
    UNGROUNDED_REFUSAL_TEXT,
)


def test_bge_query_prefix():
    """Verify BGE query prefix is formatted correctly."""
    query = "Who was Hammurabi?"
    expected = "Represent this sentence for searching relevant passages: Who was Hammurabi?"
    assert BGE_QUERY_PREFIX + query == expected


def test_tokenize():
    """Verify tokenizer extracts alphanumeric words and downcases."""
    text = "In 1215 CE, King John granted Magna Carta!"
    tokens = tokenize(text)
    assert "1215" in tokens
    assert "king" in tokens
    assert "john" in tokens
    assert "magna" in tokens
    assert "carta" in tokens


def test_sigmoid():
    """Verify sigmoid mathematical correctness."""
    assert pytest.approx(sigmoid(0.0), 0.001) == 0.5
    assert sigmoid(2.0) > 0.8
    assert sigmoid(-2.0) < 0.2


def test_off_topic_detector():
    """Verify off-topic non-history queries are recognized."""
    assert is_clearly_off_topic("How do I write python code to reverse a list?") is True
    assert is_clearly_off_topic("What is the recipe to bake a chocolate cake?") is True
    assert is_clearly_off_topic("Who won the super bowl?") is True
    # Historical query should not be flagged
    assert is_clearly_off_topic("Who was Julius Caesar?") is False
    assert is_clearly_off_topic("What caused the fall of the Western Roman Empire?") is False


def test_format_context():
    """Verify context formatting includes citation indices and metadata."""
    chunks = [
        {
            "citation_id": 1,
            "title": "Roman Empire",
            "section": "Pax Romana",
            "era": "Ancient",
            "region": "Europe",
            "text": "The Pax Romana was a period of peace.",
        },
        {
            "citation_id": 2,
            "title": "Han dynasty",
            "section": "Silk Road",
            "era": "Ancient",
            "region": "East Asia",
            "text": "Trade flourished along the Silk Road.",
        },
    ]
    formatted = format_context(chunks)
    assert "[1] Title: Roman Empire | Section: Pax Romana" in formatted
    assert "[2] Title: Han dynasty | Section: Silk Road" in formatted
    assert "The Pax Romana was a period of peace." in formatted


def test_hybrid_retriever_smoke():
    """Verify hybrid retrieval returns chunks with valid metadata."""
    retriever = HybridRetriever.get_instance()
    results = retriever.retrieve("Roman Republic Augustus Caesar", top_k=5)
    assert len(results) > 0
    first = results[0]
    assert "title" in first
    assert "section" in first
    assert "text" in first
    assert "rrf_score" in first


def test_reranker_smoke():
    """Verify cross-encoder reranks and gates relevance."""
    reranker = RerankerService.get_instance()
    candidates = [
        {"title": "Rome", "section": "Founding", "text": "Rome was founded according to legend by Romulus."},
        {"title": "Baking", "section": "Pastry", "text": "Mix sugar with butter until creamy."},
    ]
    top_chunks, is_relevant, top_score = reranker.rerank(
        query="Who founded Rome in ancient mythology?",
        candidates=candidates,
        top_k=2,
    )
    assert len(top_chunks) == 2
    assert top_chunks[0]["title"] == "Rome"
    assert top_chunks[0]["citation_id"] == 1
    assert is_relevant is True
