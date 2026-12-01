from fastapi.testclient import TestClient

import app.main as app_module

ALLOWED_ORIGIN = "http://localhost:5173"
UNLISTED_ORIGIN = "https://example.invalid"


def test_allowed_origin_gets_cors_header():
    client = TestClient(app_module.app)
    try:
        response = client.get("/", headers={"Origin": ALLOWED_ORIGIN})
        assert response.status_code == 200
        assert response.headers.get("access-control-allow-origin") == ALLOWED_ORIGIN
    finally:
        client.close()


def test_unlisted_origin_does_not_get_cors_header():
    client = TestClient(app_module.app)
    try:
        response = client.get("/", headers={"Origin": UNLISTED_ORIGIN})
        assert "access-control-allow-origin" not in response.headers
    finally:
        client.close()


def test_chat_preflight_from_allowed_origin_returns_200():
    client = TestClient(app_module.app)
    try:
        response = client.options(
            "/api/chat",
            headers={
                "Origin": ALLOWED_ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert response.status_code == 200
        assert response.headers.get("access-control-allow-origin") == ALLOWED_ORIGIN
        allowed_methods = response.headers.get("access-control-allow-methods", "")
        assert "POST" in allowed_methods
    finally:
        client.close()
