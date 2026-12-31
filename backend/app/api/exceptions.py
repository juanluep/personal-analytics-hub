"""Errores API estructurados: ``{code, message, details}`` (docs/api.md)."""

from __future__ import annotations

from fastapi import HTTPException


class ApiError(HTTPException):
    """Error HTTP con código semántico y mensaje sin datos privados."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: dict | None = None,
    ) -> None:
        super().__init__(
            status_code=status_code,
            detail={"code": code, "message": message, "details": details or {}},
        )
