"""T23 (parcial): autenticación, CSRF y control de acceso.

Cubierto en fase 1: 401 sin sesión, 403 sin CSRF, 429 por intentos fallidos y
revocación en logout. El 409 por revisión obsoleta requiere entidades de
revisión de fases posteriores y queda anotado como pendiente.
"""

from __future__ import annotations

import pytest_asyncio

from app.api.auth import hash_password
from app.models import User

USERNAME = "juanlu"
PASSWORD = "correcto-caballo-13"
WRONG = "incorrecta"


@pytest_asyncio.fixture
async def existing_user(db_session):
    user = User(username=USERNAME, password_hash=hash_password(PASSWORD))
    db_session.add(user)
    await db_session.commit()
    return user


async def test_login_rejects_wrong_credentials(api_client, existing_user):
    response = await api_client.client.post(
        "/api/v1/auth/login", json={"username": USERNAME, "password": WRONG}
    )
    assert response.status_code == 401
    body = response.json()
    assert body["code"] == "invalid_credentials"
    assert body["message"]
    assert "details" in body


async def test_login_rate_limited_after_failures(api_client, existing_user):
    for _ in range(5):
        response = await api_client.client.post(
            "/api/v1/auth/login", json={"username": USERNAME, "password": WRONG}
        )
        assert response.status_code == 401
    blocked = await api_client.client.post(
        "/api/v1/auth/login", json={"username": USERNAME, "password": WRONG}
    )
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "rate_limited"


async def test_login_success_sets_cookie_and_csrf(api_client, existing_user):
    response = await api_client.client.post(
        "/api/v1/auth/login", json={"username": USERNAME, "password": PASSWORD}
    )
    assert response.status_code == 200
    body = response.json()
    assert "csrf_token" in body
    assert "pah_session" in api_client.client.cookies


async def test_sources_requires_session(api_client, existing_user):
    # Sin cookie: 401 y sin datos
    denied = await api_client.client.get("/api/v1/sources")
    assert denied.status_code == 401
    assert denied.json()["code"] == "unauthenticated"

    login = await api_client.client.post(
        "/api/v1/auth/login", json={"username": USERNAME, "password": PASSWORD}
    )
    assert login.status_code == 200
    allowed = await api_client.client.get("/api/v1/sources")
    assert allowed.status_code == 200
    payload = allowed.json()
    assert "sources" in payload and "recent_runs" in payload


async def test_mutations_require_csrf_and_logout_revokes(api_client, existing_user):
    client = api_client.client
    login = await client.post(
        "/api/v1/auth/login", json={"username": USERNAME, "password": PASSWORD}
    )
    csrf = login.json()["csrf_token"]

    # Mutación autenticada sin cabecera CSRF -> 403
    no_header = await client.post("/api/v1/auth/logout")
    assert no_header.status_code == 403
    assert no_header.json()["code"] == "csrf_required"

    # CSRF incorrecto -> 403
    bad_header = await client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": "falso"})
    assert bad_header.status_code == 403
    assert bad_header.json()["code"] == "csrf_invalid"

    # CSRF correcto -> revoca la sesión
    logout = await client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert logout.status_code == 200

    # La cookie antigua ya no vale
    after = await client.get("/api/v1/sources")
    assert after.status_code == 401


async def test_login_password_min_length_is_validated(api_client):
    response = await api_client.client.post(
        "/api/v1/auth/login", json={"username": "", "password": ""}
    )
    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
