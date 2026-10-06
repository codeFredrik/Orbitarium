"""
Integration tests for Chronicle FastAPI endpoints:
- GET /healthz
- GET /api/topics
- POST /api/chat (SSE response and input validation)
"""

import pytest
from httpx import ASGITransport, AsyncClient
from app.main import app


@pytest.mark.asyncio
async def test_healthz_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/healthz")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "healthy"
        assert data["app"] == "Chronicle"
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
        assert "All" in data["eras"]
        assert "Ancient" in data["eras"]
        assert "Medieval" in data["eras"]
        assert len(data["starter_questions"]) >= 5


@pytest.mark.asyncio
async def test_chat_off_topic_refusal():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "message": "Write Python code to reverse a binary tree",
            "history": [],
            "era": "All",
            "region": "All",
        }
        resp = await client.post("/api/chat", json=payload)
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        body_text = resp.text
        assert "refused_off_topic" in body_text
        assert "archives" in body_text


@pytest.mark.asyncio
async def test_chat_historical_query():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "message": "What was the Code of Hammurabi?",
            "history": [],
            "era": "Ancient",
            "region": "Near East & North Africa",
        }
        resp = await client.post("/api/chat", json=payload)
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        body_text = resp.text
        assert "event: token" in body_text
        assert "event: done" in body_text


@pytest.mark.asyncio
async def test_input_validation_empty():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "message": "   ",
            "history": [],
        }
        resp = await client.post("/api/chat", json=payload)
        assert resp.status_code == 422
