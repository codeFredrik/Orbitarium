from fastapi.testclient import TestClient
import pytest

import app.main as app_module
from app.config import settings


def test_built_frontend_is_served_and_api_routes_keep_priority():
    index_file = app_module.FRONTEND_DIST_DIR / "index.html"
    if not index_file.is_file():
        pytest.skip("frontend/dist is not built")

    client = TestClient(app_module.app)
    try:
        response = client.get("/")
        assert response.status_code == 200
        assert "Orbitarium" in response.text

        topics_response = client.get("/api/topics")
        assert topics_response.status_code == 200
        assert "application/json" in topics_response.headers["content-type"]
        assert isinstance(topics_response.json()["facets"], list)
    finally:
        client.close()


def test_api_routes_keep_json_priority_over_built_frontend():
    index_file = app_module.FRONTEND_DIST_DIR / "index.html"
    if not index_file.is_file():
        pytest.skip("frontend/dist is not built")

    client = TestClient(app_module.app)
    try:
        for path in ("/api/topics", "/healthz", "/api/map"):
            response = client.get(path)
            assert response.status_code == 200, path
            content_type = response.headers.get("content-type", "")
            assert content_type.startswith("application/json"), (path, content_type)
            assert "<html" not in response.text.lower(), path
    finally:
        client.close()


def test_missing_dist_falls_back_to_static_index(monkeypatch, tmp_path):
    missing_dist = tmp_path / "missing-dist"
    monkeypatch.setattr(app_module, "FRONTEND_DIST_DIR", missing_dist)

    static_index = settings.STATIC_DIR / "index.html"
    assert static_index.is_file()

    client = TestClient(app_module.app)
    try:
        response = client.get("/")
        assert response.status_code == 200
        assert response.content == static_index.read_bytes()
    finally:
        client.close()
