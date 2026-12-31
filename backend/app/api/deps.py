"""Dependencias: sesión de BD, ajustes, sesión de usuario y validación CSRF."""

from __future__ import annotations

from datetime import UTC, datetime
from hashlib import sha256
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.exceptions import ApiError
from app.core.config import Settings
from app.models import UserSession

SESSION_COOKIE = "pah_session"
SESSION_TTL_SECONDS = 7 * 24 * 3600


async def get_db(request: Request) -> AsyncSession:
    """Sesión de base de datos por petición."""
    factory = request.app.state.session_factory
    async with factory() as session:
        yield session


async def get_settings_dep(request: Request) -> Settings:
    """Ajustes de la aplicación."""
    return request.app.state.settings


async def get_user_session(
    request: Request, db: Annotated[AsyncSession, Depends(get_db)]
) -> UserSession:
    """Sesión válida o 401; nunca revela si el problema es cookie o revocación."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise ApiError(401, "unauthenticated", "Se requiere sesión")
    token_hash = sha256(token.encode("utf-8")).hexdigest()
    from sqlalchemy import select

    stmt = select(UserSession).where(UserSession.token_hash == token_hash)
    record = (await db.execute(stmt)).scalar_one_or_none()
    if record is None or record.revoked_at is not None or record.expires_at <= datetime.now(UTC):
        raise ApiError(401, "unauthenticated", "Sesión inválida o caducada")
    return record


async def require_csrf(
    request: Request, session: Annotated[UserSession, Depends(get_user_session)]
) -> UserSession:
    """Mutaciones autenticadas exigen ``X-CSRF-Token`` igual al de la sesión."""
    provided = request.headers.get("X-CSRF-Token", "")
    if not provided:
        raise ApiError(403, "csrf_required", "Falta la cabecera X-CSRF-Token")
    if provided != session.csrf_token:
        raise ApiError(403, "csrf_invalid", "Token CSRF incorrecto")
    return session
