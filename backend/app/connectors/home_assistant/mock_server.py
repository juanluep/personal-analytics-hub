"""Mock de Home Assistant para pruebas con datos sintéticos.

- REST: ``httpx.MockTransport`` con ``/api/``, ``/api/states``,
  ``/api/states/<id>`` y ``/api/history/period/<inicio>?end_time=...``.
  Reproduce el requisito de ``end_time`` y la respuesta por entidad,
  incluyendo el estado inicial de cada ventana.
- WebSocket: servidor ``websockets`` local con handshake ``auth_required`` /
  ``auth_ok`` / ``subscribe_events`` y escenarios de error.

No usa datos personales: las fixtures son sintéticas (docs/testing.md).
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Sequence
from datetime import datetime

import httpx
import websockets

from app.core.timeutil import format_ha_instant, parse_instant

EMPTY_STATES: dict[str, list[dict]] = {}


def build_rest_transport(
    dataset: dict[str, list[dict]],
    *,
    scenario: str = "ok",
    request_log: list[str] | None = None,
) -> httpx.MockTransport:
    """Transporte HTTPX que simula la API REST de HA sobre ``dataset``.

    Escenarios de ``scenario``:
    - ``ok``: comportamiento normal.
    - ``auth_invalid``: 401 en todas las rutas.
    - ``rate_limited``: 429 con ``Retry-After: 30``.
    - ``timeout``: la respuesta nunca llega (fuerza el timeout del cliente).
    """
    dataset = dataset or {}

    def sample_instant(sample: dict) -> datetime:
        return parse_instant(sample.get("last_updated") or sample["last_changed"])

    def handler(request: httpx.Request) -> httpx.Response:
        if request_log is not None:
            request_log.append(f"{request.method} {request.url.path}?{request.url.query}")

        if scenario == "auth_invalid":
            return httpx.Response(401, json={"message": "Unauthorized"})
        if scenario == "rate_limited":
            return httpx.Response(
                429, json={"message": "Rate limit"}, headers={"Retry-After": "30"}
            )
        if scenario == "timeout":
            # El cliente de prueba usa un timeout corto: se produce HaTimeout.
            raise httpx.ReadTimeout("simulated server hang")

        path = request.url.path
        if path == "/api/":
            return httpx.Response(200, json={"message": "API running."})

        if path == "/api/states":
            latest: dict[str, dict] = {}
            for entity_id, samples in dataset.items():
                if samples:
                    latest[entity_id] = samples[-1]
            return httpx.Response(200, json=list(latest.values()))

        if path.startswith("/api/states/"):
            entity_id = path.removeprefix("/api/states/")
            samples = dataset.get(entity_id)
            if not samples:
                return httpx.Response(404, json={"message": "Entity not found."})
            return httpx.Response(200, json=samples[-1])

        if path.startswith("/api/history/period/"):
            start = parse_instant(path.removeprefix("/api/history/period/"))
            end_param = request.url.params.get("end_time")
            if not end_param:
                return httpx.Response(400, json={"message": "end_time is required"})
            end = parse_instant(end_param)
            requested = (request.url.params.get("filter_entity_id") or "").split(",")
            requested = [item for item in requested if item]
            rows: list[list[dict]] = []
            for entity_id in requested:
                samples = dataset.get(entity_id, [])
                initial = [s for s in samples if sample_instant(s) <= start]
                window = [s for s in samples if start < sample_instant(s) <= end]
                # Estado inicial de la ventana + cambios dentro de (start, end]
                combined = ([initial[-1]] if initial else []) + window
                if combined:
                    rows.append(combined)
            return httpx.Response(200, json=rows)

        return httpx.Response(404, json={"message": "Unknown route"})

    return httpx.MockTransport(handler)


def push_state(
    dataset: dict[str, list[dict]],
    entity_id: str,
    occurred_at: datetime,
    state: str,
    attributes: dict | None = None,
) -> dict:
    """Añade una muestra sintética al dataset y la devuelve."""
    sample = {
        "entity_id": entity_id,
        "state": state,
        "last_changed": format_ha_instant(occurred_at),
        "last_updated": format_ha_instant(occurred_at),
        "attributes": attributes or {},
    }
    dataset.setdefault(entity_id, []).append(sample)
    return sample


class MockHaWebSocketServer:
    """Servidor WebSocket local que implementa el handshake de HA.

    ``events`` se envían a cada suscriptor tras el reconocimiento de la
    suscripción. ``scenario="auth_invalid"`` rechaza el token.
    """

    def __init__(
        self,
        token: str,
        events: Sequence[dict],
        *,
        scenario: str = "ok",
        delay_seconds: float = 0.05,
    ) -> None:
        self._token = token
        self._events = list(events)
        self._scenario = scenario
        self._delay = delay_seconds
        self._server: websockets.asyncio.server.Server | None = None  # type: ignore[name-defined]
        self.url: str = ""

    async def start(self) -> None:
        self._server = await websockets.serve(self._handler, host="127.0.0.1", port=0, max_queue=1)
        port = self._server.sockets[0].getsockname()[1]
        self.url = f"ws://127.0.0.1:{port}/api/websocket"

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()

    async def _handler(self, websocket) -> None:  # type: ignore[no-untyped-def]
        try:
            await websocket.send(json.dumps({"type": "auth_required"}))
            auth = json.loads(await websocket.recv())
            if auth.get("type") != "auth":
                await websocket.close(code=1008)
                return
            if self._scenario == "auth_invalid" or auth.get("access_token") != self._token:
                await websocket.send(
                    json.dumps({"type": "auth_invalid", "message": "Invalid access token"})
                )
                await websocket.close(code=1008)
                return
            await websocket.send(json.dumps({"type": "auth_ok", "ha_version": "2026.12.0"}))
            subscribe = json.loads(await websocket.recv())
            if subscribe.get("type") != "subscribe_events":
                await websocket.close(code=1008)
                return
            await websocket.send(
                json.dumps({"id": subscribe.get("id"), "type": "result", "success": True})
            )
            for event in self._events:
                await asyncio.sleep(self._delay)
                await websocket.send(
                    json.dumps({"id": subscribe.get("id"), "type": "event", "event": event})
                )
            # Mantener la conexión abierta hasta que el cliente cierre.
            async for _ in websocket:
                await asyncio.sleep(self._delay)
        except Exception:
            pass
