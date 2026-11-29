import asyncio

import httpx
import pytest
from fastapi import FastAPI

from backend.cors import allowed_origins, configure_cors


@pytest.mark.parametrize("value", ["*", "https://*.example.com", "null", "ftp://example.com", "https://example.com/path", "https://u:p@example.com", "https://example.com?x=1", "https://example.com:bad"])
def test_unsafe_or_invalid_policy_is_rejected(monkeypatch, value):
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", value)
    with pytest.raises(RuntimeError):
        allowed_origins()


@pytest.mark.parametrize("origin,allowed", [
    ("https://app.example.com", True),
    ("https://app.example.com.evil.example", False),
    ("http://app.example.com", False),
    ("https://app.example.com:8443", False),
    ("null", False),
])
def test_browser_policy_on_actual_and_preflight_requests(monkeypatch, origin, allowed):
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://app.example.com")
    app = FastAPI()
    configure_cors(app)

    @app.get("/probe")
    def probe():
        return {"ok": True}

    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            actual = await client.get("/probe", headers={"Origin": origin})
            preflight = await client.options("/probe", headers={
                "Origin": origin, "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "Authorization,Content-Type",
            })
            for response in (actual, preflight):
                assert response.headers.get("access-control-allow-origin") == (origin if allowed else None)
            assert preflight.status_code == (200 if allowed else 400)
    asyncio.run(run())


def test_unconfigured_policy_does_not_allow_cross_origin(monkeypatch):
    monkeypatch.delenv("CORS_ALLOWED_ORIGINS", raising=False)
    assert allowed_origins() == []
