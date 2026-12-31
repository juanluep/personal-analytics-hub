"""Limitador de intentos de login en memoria (fase 1, un solo proceso).

Ventana fija deslizante por ``username``+``client``: 5 fallos / 5 minutos.
En producción con TLS la exposición es mínima; si el worker y la API se
separan en procesos distintos se centralizará en base de datos.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque


class LoginRateLimiter:
    """Cuenta intentos fallidos por clave durante una ventana."""

    def __init__(self, *, max_attempts: int = 5, window_seconds: float = 300.0) -> None:
        self._max_attempts = max_attempts
        self._window = window_seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str, now: float) -> None:
        failures = self._failures[key]
        while failures and now - failures[0] > self._window:
            failures.popleft()

    def is_blocked(self, key: str) -> bool:
        now = time.monotonic()
        self._prune(key, now)
        return len(self._failures[key]) >= self._max_attempts

    def record_failure(self, key: str) -> None:
        self._failures[key].append(time.monotonic())

    def reset(self, key: str) -> None:
        self._failures.pop(key, None)
