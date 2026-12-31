"""Cliente WebSocket de Home Assistant (solo lectura, ``subscribe_events``).

Flujo documentado en docs/architecture.md:
1. Conectar a ``/api/websocket`` y recibir ``auth_required``.
2. Autenticar con token largo (mensaje ``auth``).
3. Suscribirse a ``state_changed`` y procesar eventos conforme llegan.
4. Reconexión con retraso exponencial y jitter ante cortes; un fallo de
   autenticación no se reintenta (credenciales inválidas).

El filtro por allowlist lo aplica el llamador (``ingestion.listener``).
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import ssl
from collections.abc import Awaitable, Callable

import websockets

from app.connectors.home_assistant.errors import HaAuthError, HaConnectorError

logger = logging.getLogger(__name__)

EventCallback = Callable[[dict], Awaitable[None]]


def backoff_delay(
    attempt: int, *, base: float = 1.0, cap: float = 60.0, max_jitter: float = 0.5
) -> float:
    """Retraso exponencial con jitter limitado (reintentos con jitter, docs/architecture.md)."""
    if attempt < 0:
        raise ValueError("attempt no puede ser negativo")
    raw = min(base * (2**attempt), cap)
    low, high = raw * (1 - max_jitter), raw * (1 + max_jitter)
    return random.uniform(low, high)


class HaWebSocketClient:
    """Escucha ``state_changed`` con autenticación por token."""

    def __init__(
        self,
        url: str,
        token: str,
        on_event: EventCallback,
        *,
        connect_timeout: float = 10.0,
    ) -> None:
        if not url:
            raise ValueError("HA WS_URL es obligatorio para el listener")
        if not token:
            raise ValueError("HA_TOKEN es obligatorio para el listener")
        self._url = url.rstrip("/")
        self._token = token
        self._on_event = on_event
        self._connect_timeout = connect_timeout
        self._message_id = 0
        self._ssl_context: bool | ssl.SSLContext = True if url.startswith("wss://") else None

    def _next_id(self) -> int:
        self._message_id += 1
        return self._message_id

    async def _authenticate(self, ws: websockets.ClientConnection) -> None:
        hello = json.loads(await ws.recv())
        if hello.get("type") != "auth_required":
            raise HaConnectorError("HaConnectorError: handshake inesperado del WebSocket")
        await ws.send(json.dumps({"type": "auth", "access_token": self._token}))
        verdict = json.loads(await ws.recv())
        if verdict.get("type") != "auth_ok":
            # El mensaje de HA es texto descriptivo; no contiene credenciales.
            reason = verdict.get("message", "credenciales rechazadas")
            raise HaAuthError(f"HaAuthError: {reason}")

    async def _subscribe(self, ws: websockets.ClientConnection) -> int:
        subscribe_id = self._next_id()
        await ws.send(
            json.dumps(
                {"id": subscribe_id, "type": "subscribe_events", "event_type": "state_changed"}
            )
        )
        ack = json.loads(await ws.recv())
        if not ack.get("success"):
            reason = ack.get("error", {}).get("message", "suscripción rechazada")
            raise HaConnectorError(f"HaConnectorError: suscripción rechazada ({reason})")
        return subscribe_id

    async def _handle_event(self, event: dict) -> None:
        try:
            await self._on_event(event)
        except Exception:
            logger.exception("HaWebSocketClient: error procesando evento (continuando)")

    async def listen_forever(self, stop: asyncio.Event) -> None:
        """Escucha hasta que ``stop`` se active; reconecta con backoff."""
        attempt = 0
        while not stop.is_set():
            try:
                async with websockets.connect(
                    self._url,
                    open_timeout=self._connect_timeout,
                    ssl=self._ssl_context,
                ) as ws:
                    await self._authenticate(ws)
                    await self._subscribe(ws)
                    attempt = 0
                    logger.info("HaWebSocketClient: suscrito a state_changed")
                    async for raw in ws:
                        message = json.loads(raw)
                        if message.get("type") == "ping":
                            await ws.send(json.dumps({"id": self._next_id(), "type": "pong"}))
                        elif message.get("type") == "event":
                            await self._handle_event(message.get("event") or {})
            except HaAuthError:
                # Credenciales inválidas: reintentar no tiene sentido.
                raise
            except Exception as exc:
                logger.warning(
                    "HaWebSocketClient: conexión perdida (%s), reintento %d",
                    type(exc).__name__,
                    attempt,
                )
            if stop.is_set():
                break
            delay = backoff_delay(attempt)
            attempt += 1
            try:
                await asyncio.wait_for(stop.wait(), timeout=delay)
            except TimeoutError:
                continue
