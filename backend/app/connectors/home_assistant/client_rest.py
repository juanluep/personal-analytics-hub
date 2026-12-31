"""Cliente REST de Home Assistant (solo lectura).

Reglas de docs/home-assistant.md y docs/architecture.md:
- Únicamente ``GET``; PAH nunca hace ``set_state`` ni llama a servicios.
- El histórico exige ``end_time`` explícito (sin él, HA recorta la ventana y
  el resultado sería engañoso: T01).
- No se restringe a cambios significativos ni se omiten atributos.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime

import httpx

from app.connectors.home_assistant.errors import (
    HaAuthError,
    HaRateLimited,
    HaTimeout,
    HaUnavailable,
)
from app.connectors.home_assistant.messages import HaSample, parse_history, parse_sample
from app.core.timeutil import format_ha_instant


class HaRestClient:
    """Cliente REST autenticado por token largo, con reutilización de conexión."""

    def __init__(
        self,
        base_url: str,
        token: str,
        *,
        verify_tls: bool = True,
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not base_url:
            raise ValueError("HA_URL es obligatorio para el conector REST")
        if not token:
            raise ValueError("HA_TOKEN es obligatorio para el conector REST")
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {token}"},
            verify=verify_tls,
            timeout=timeout,
            transport=transport,
            follow_redirects=False,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _get(self, path: str, params: Mapping[str, str] | None = None) -> httpx.Response:
        try:
            response = await self._client.get(path, params=params)
        except httpx.TimeoutException as exc:
            msg = f"HaTimeout: la fuente no respondió en {self._client.timeout.connect!s}"
            raise HaTimeout(msg) from exc
        except httpx.HTTPError as exc:
            raise HaUnavailable(f"HaUnavailable: red o protocolo ({type(exc).__name__})") from exc
        return self._raise_for_status(response)

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> httpx.Response:
        if response.status_code in (401, 403):
            raise HaAuthError("HaAuthError: credenciales rechazadas por Home Assistant")
        if response.status_code == 429:
            retry_after: float | None = None
            raw = response.headers.get("Retry-After")
            if raw is not None and raw.isdigit():
                retry_after = float(raw)
            raise HaRateLimited(
                "HaRateLimited: límite de uso alcanzado (429)", retry_after=retry_after
            )
        if response.status_code >= 500:
            raise HaUnavailable(f"HaUnavailable: estado HTTP {response.status_code}")
        if response.status_code == 404:
            raise HaUnavailable("HaUnavailable: recurso o entidad no disponible (404)")
        if response.status_code >= 400:
            raise HaUnavailable(f"HaUnavailable: estado HTTP {response.status_code}")
        return response

    async def api_status(self) -> dict:
        """``GET /api/``: comprobación mínima de conectividad."""
        response = await self._get("/api/")
        return response.json()

    async def get_state(self, entity_id: str) -> HaSample:
        """``GET /api/states/<entity_id>``: estado actual de una entidad."""
        response = await self._get(f"/api/states/{entity_id}")
        return parse_sample(response.json())

    async def get_all_states(self) -> list[HaSample]:
        """``GET /api/states``: todos los estados; el llamador filtra por allowlist."""
        response = await self._get("/api/states")
        return [parse_sample(item) for item in response.json()]

    async def get_history(
        self,
        start: datetime,
        end: datetime,
        entity_ids: Sequence[str],
    ) -> dict[str, list[HaSample]]:
        """``GET /api/history/period/<inicio>`` con ``end_time`` explícito.

        Sin ``end_time``, Home Assistant devuelve solo hasta +24 h desde el
        inicio (docs/home-assistant.md); por eso el parámetro es obligatorio
        y la omisión se detecta como error de contrato (T01).
        """
        if end is None:
            raise ValueError("end (end_time) es obligatorio: sin él HA recorta la ventana")
        if end <= start:
            raise ValueError("end debe ser posterior a start (intervalo semiabierto [start, end))")
        if not entity_ids:
            return {}
        response = await self._get(
            f"/api/history/period/{format_ha_instant(start)}",
            params={
                "end_time": format_ha_instant(end),
                "filter_entity_id": ",".join(entity_ids),
            },
        )
        return parse_history(response.json())
