"""Autenticación de un usuario: login/logout con sesión y CSRF (T23)."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from hashlib import sha256

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import SESSION_COOKIE, SESSION_TTL_SECONDS, get_db, get_user_session, require_csrf
from app.api.exceptions import ApiError
from app.api.rate_limit import LoginRateLimiter
from app.models import User, UserSession

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

_hasher = PasswordHasher()


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


def hash_password(password: str) -> str:
    """Hash Argon2id de una contraseña (docs/security.md)."""
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def _rate_key(request: Request, username: str) -> str:
    client = request.client.host if request.client else "unknown"
    return f"{username}@{client}"


@router.post("/login")
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Depends = Depends(get_db),
) -> dict:
    """Crea una sesión opaca y devuelve el token CSRF para mutaciones."""
    limiter: LoginRateLimiter = request.app.state.login_rate_limiter
    key = _rate_key(request, payload.username)
    if limiter.is_blocked(key):
        raise ApiError(429, "rate_limited", "Demasiados intentos; espera antes de reintentar")

    stmt = select(User).where(User.username == payload.username)
    user = (await db.execute(stmt)).scalar_one_or_none()
    if user is None or not verify_password(user.password_hash, payload.password):
        limiter.record_failure(key)
        raise ApiError(401, "invalid_credentials", "Usuario o contraseña incorrectos")

    limiter.reset(key)
    token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    session = UserSession(
        user_id=user.id,
        token_hash=sha256(token.encode("utf-8")).hexdigest(),
        csrf_token=csrf_token,
        expires_at=datetime.now(UTC) + timedelta(seconds=SESSION_TTL_SECONDS),
    )
    db.add(session)
    await db.commit()

    secure = request.app.state.settings.app_env == "production"
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=secure,
    )
    return {"csrf_token": csrf_token}


@router.post("/logout")
async def logout(
    response: Response,
    session: Depends = Depends(require_csrf),
    db: Depends = Depends(get_db),
) -> dict:
    """Revoca la sesión actual (mutación: exige CSRF)."""
    session.revoked_at = datetime.now(UTC)
    await db.commit()
    response.delete_cookie(SESSION_COOKIE)
    return {"status": "logged_out"}


@router.get("/session")
async def current_session(
    db: Depends = Depends(get_db),
    session: Depends = Depends(get_user_session),
) -> dict:
    """Sesión vigente: permite recargar la SPA sin re-login.

    El token CSRF se devuelve solo a una petición ya autenticada con la
    cookie HttpOnly (SameSite la protege de envíos cruzados).
    """
    stmt = select(User).where(User.id == session.user_id)
    user = (await db.execute(stmt)).scalar_one()
    return {
        "username": user.username,
        "csrf_token": session.csrf_token,
        "expires_at": session.expires_at.isoformat(),
    }
