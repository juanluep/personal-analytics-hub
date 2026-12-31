"""Health: liveness sin dependencias y readiness con comprobación de BD."""

from __future__ import annotations

import httpx
import pytest_asyncio

from app.api.rate_limit import LoginRateLimiter
from app.core.db import build_db_engine, build_session_factory
from app.main import create_app
from tests.conftest import make_test_settings


async def test_liveness_without_dependencies():
    settings = make_test_settings()
    app = create_app(settings)
    app.state.settings = settings
    app.state.session_factory = build_session_factory(build_db_engine(settings, timeout=1))
    app.state.login_rate_limiter = LoginRateLimiter()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_readiness_ok_with_database(api_client):
    response = await api_client.client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["checks"]["database"] == "ok"


@pytest_asyncio.fixture
async def broken_db_client():
    settings = make_test_settings(db_port=59999)  # nada escucha ahí
    app = create_app(settings)
    engine = build_db_engine(settings, timeout=1)
    app.state.settings = settings
    app.state.session_factory = build_session_factory(engine)
    app.state.login_rate_limiter = LoginRateLimiter()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client
    await engine.dispose()


async def test_readiness_fails_without_database(broken_db_client):
    response = await broken_db_client.get("/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["code"] == "db_unavailable"
    # Sin detalles internos: no hay host, puerto ni credenciales en la respuesta
    assert "59999" not in body["message"]
    assert "details" in body


async def test_request_id_header_present(api_client):
    response = await api_client.client.get("/health/live")
    assert response.headers.get("X-Request-ID")
