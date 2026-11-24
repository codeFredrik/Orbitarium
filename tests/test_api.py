"""
Integration tests for the Orbitarium FastAPI endpoints:
- GET /healthz
- GET /api/topics (facet counts, year range, defensive era/region)
- POST /api/chat (SSE sources event, validation, filters, guardrails)
"""

import json
from collections import Counter

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.main import app
from app.rag.generate import GenerationService


@pytest.fixture
def no_llm(monkeypatch):
    """Keep chat tests offline/deterministic by disabling the live client."""
    monkeypatch.setattr(GenerationService, "get_client", lambda self: None)


@pytest.mark.asyncio
async def test_healthz_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/healthz")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "healthy"
        assert data["app"] == "Orbitarium"
        assert data["total_chunks"] > 0
        assert "embedding_model" in data
        assert "reranker_model" in data


@pytest.mark.asyncio
async def test_topics_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/topics")
        assert resp.status_code == 200
        data = resp.json()

        # History-only fields must exist as plain lists, never crash.
        assert isinstance(data["eras"], list)
        assert isinstance(data["regions"], list)
        assert data["eras"] == ["All"]
        assert data["regions"] == ["All"]

        assert len(data["starter_questions"]) >= 5
        assert data["starter_questions"][0]["question"]

        facet_keys = [facet["key"] for facet in data["facets"]]
        assert facet_keys == ["category", "agency"]

        facet_by_key = {facet["key"]: facet for facet in data["facets"]}
        for facet in data["facets"]:
            assert facet["values"]
            for value in facet["values"]:
                assert "count" in value
                assert value["count"] >= 0

        assert sum(v["count"] for v in facet_by_key["category"]["values"]) > 0
        assert sum(v["count"] for v in facet_by_key["agency"]["values"]) > 0

        year_range = data["year_range"]
        assert len(year_range) == 2
        assert isinstance(year_range[0], int)
        assert isinstance(year_range[1], int)
        assert year_range[0] <= year_range[1]


@pytest.mark.asyncio
async def test_chat_off_topic_refusal(no_llm):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {"message": "Write Python code to reverse a binary tree", "history": []}
        resp = await client.post("/api/chat", json=payload)
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        body_text = resp.text
        assert "refused_off_topic" in body_text
        assert "observatory" in body_text


@pytest.mark.asyncio
async def test_chat_space_query_emits_sources_before_tokens(no_llm):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "message": "What was Sputnik 1?",
            "history": [],
            "filters": {"category": "missions", "agency": "soviet_russian"},
            "year_min": 1950,
            "year_max": 1965,
        }
        resp = await client.post("/api/chat", json=payload)
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]

        body_text = resp.text
        assert "event: sources" in body_text
        assert "event: token" in body_text
        assert "event: done" in body_text
        # Sources must be announced before the first answer token.
        assert body_text.index("event: sources") < body_text.index("event: token")

        sources_block = body_text.split("event: sources", 1)[1].split("event:", 1)[0]
        data_line = next(
            line for line in sources_block.splitlines() if line.startswith("data: ")
        )
        sources = json.loads(data_line[len("data: "):])

        assert sources, "grounded Sputnik query should yield sources"
        assert len(sources) <= settings.TOP_K_RERANK

        required_keys = {
            "id",
            "chunk_id",
            "title",
            "section",
            "url",
            "category",
            "agency",
            "year",
            "image_url",
            "score",
        }
        for source in sources:
            assert required_keys <= set(source)
            assert source["category"] == "missions"
            assert source["agency"] == "soviet_russian"
            assert source["year"] is None or 1950 <= source["year"] <= 1965

        title_counts = Counter(source["title"] for source in sources)
        assert max(title_counts.values()) <= settings.MAX_CHUNKS_PER_ARTICLE


@pytest.mark.asyncio
async def test_chat_unknown_filter_key_rejected():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "message": "What was Sputnik 1?",
            "history": [],
            "filters": {"era": "Ancient"},
        }
        resp = await client.post("/api/chat", json=payload)
        assert resp.status_code == 422
        assert "Unknown filter" in resp.text
        assert "category" in resp.text


@pytest.mark.asyncio
async def test_chat_unknown_filter_value_rejected():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "message": "What was Sputnik 1?",
            "history": [],
            "filters": {"category": "not_a_real_category"},
        }
        resp = await client.post("/api/chat", json=payload)
        assert resp.status_code == 422
        assert "Unknown value" in resp.text


@pytest.mark.asyncio
async def test_input_validation_empty():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {"message": "   ", "history": []}
        resp = await client.post("/api/chat", json=payload)
        assert resp.status_code == 422
