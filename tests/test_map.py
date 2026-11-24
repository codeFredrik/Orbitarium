"""
Tests for the precomputed 3D star map artifact and GET /api/map:
- row count matches metadata/FAISS length
- all coordinates fall within [-1, 1]
- title_idx indexes into the unique titles list
- /api/map returns 200 with the same n
- a conditional second request returns 304
"""

import json

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.main import app

MAP_PATH = settings.DATA_DIR / "map.json"
METADATA_PATH = settings.DATA_DIR / "metadata.json"


@pytest.fixture(scope="module")
def map_payload():
    assert MAP_PATH.exists(), (
        f"{MAP_PATH} is missing; run `python scripts/build_map.py` first."
    )
    return json.loads(MAP_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def metadata():
    return json.loads(METADATA_PATH.read_text(encoding="utf-8"))


def test_map_row_count_matches_metadata(map_payload, metadata):
    """Every per-chunk column has one entry per metadata/FAISS row."""
    assert map_payload["version"] == 1
    assert map_payload["n"] == len(metadata)

    for key in ("x", "y", "z", "title_idx", "category", "agency", "year"):
        assert len(map_payload[key]) == len(metadata), key


def test_map_coordinates_within_unit_range(map_payload):
    """UMAP axes are normalized and rounded into [-1, 1]."""
    for axis in ("x", "y", "z"):
        values = map_payload[axis]
        assert all(-1.0 <= value <= 1.0 for value in values), axis


def test_map_title_idx_indexes_into_titles(map_payload, metadata):
    """title_idx is a valid index and matches the row's metadata title."""
    titles = map_payload["titles"]
    assert titles
    assert len(titles) == len(set(titles))

    for idx in map_payload["title_idx"]:
        assert isinstance(idx, int)
        assert 0 <= idx < len(titles)

    for i, chunk in enumerate(metadata):
        assert titles[map_payload["title_idx"][i]] == chunk["title"]


@pytest.mark.asyncio
async def test_api_map_returns_map(map_payload):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/map")
        assert resp.status_code == 200
        assert resp.headers["cache-control"] == "public, max-age=3600"
        assert resp.headers["etag"]

        data = resp.json()
        assert data["n"] == map_payload["n"]
        assert len(data["x"]) == data["n"]


@pytest.mark.asyncio
async def test_api_map_if_none_match_returns_304():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        first = await client.get("/api/map")
        assert first.status_code == 200
        etag = first.headers["etag"]

        second = await client.get(
            "/api/map", headers={"If-None-Match": etag}
        )
        assert second.status_code == 304
        assert second.content == b""
        assert second.headers["etag"] == etag


@pytest.mark.asyncio
async def test_healthz_reports_map_presence():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/healthz")
        assert resp.status_code == 200
        assert resp.json()["map"] is True
