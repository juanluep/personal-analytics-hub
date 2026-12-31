"""Prueba de conectividad de solo lectura contra Home Assistant (fase 1).

Uso (desde backend/, con .env configurado):
    uv run python scripts/ha_readonly_smoke.py [--days 2] [--ingest]

Qué hace (todo GET, sin set_state ni servicios):
1. GET /api/                        -> conectividad básica.
2. GET /api/states                  -> cobertura del allowlist habilitado.
3. GET /api/history/period (con end_time explícito, ventanas de 24 h)
   para el acumulado solar y el medidor de red.
4. Con --ingest: un ciclo de sondeo y un mini-backfill contra la BD
   desechable local para validar la ingesta real de extremo a extremo.

Salida saneada: nunca imprime el token, la URL completa ni coordenadas;
solo entidades del allowlist (la sección personal está excluida en fase 1).
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.connectors.home_assistant.client_rest import HaRestClient
from app.connectors.home_assistant.errors import HaConnectorError
from app.core.config import get_settings
from app.core.logging import sanitize_error

REPRESENTATIVE = [
    "sensor.cuartillo_inversor_potencia_activa",
    "sensor.cuartillo_inversor_rendimiento_total",
    "sensor.salita_medidor_de_energia_potencia_activa",
    "sensor.salita_medidor_de_energia_consumo",
    "climate.aire_charo",
    "sensor.estudio_juanlu_aire_juanlu_consumo_total_de_energia",
    "sensor.azotea_inferior_termo_azotea_potencia",
    "sensor.temperatura_media_de_la_casa",
]
HISTORY_ENTITIES = [
    "sensor.cuartillo_inversor_rendimiento_total",
    "sensor.salita_medidor_de_energia_consumo",
    "sensor.salita_medidor_de_energia_energia_exportada",
]


def show(label: str, value: object) -> None:
    print(f"{label:<52} {value}")


async def main(days: int, ingest: bool) -> int:
    settings = get_settings()
    if not settings.ha_url or not settings.ha_token:
        print("Falta HA_URL o HA_TOKEN en .env (no se admiten por argumento).")
        return 2

    from app.ingestion.entity_map import load_entity_map

    specs = load_entity_map(settings.ha_entity_map, kiosk_enabled=settings.ha_kiosk_enabled)
    enabled = {spec.entity_id: spec for spec in specs if spec.enabled}

    rest = HaRestClient(
        settings.ha_url,
        settings.ha_token,
        verify_tls=settings.ha_verify_tls,
        timeout=settings.ha_timeout_seconds,
    )
    print("== Prueba de solo lectura contra HA (salida saneada) ==")
    show("entidades habilitadas en allowlist", len(enabled))

    # 1) Conectividad
    try:
        status = await rest.api_status()
        show("GET /api/", status.get("message"))
    except HaConnectorError as exc:
        print(f"FALLO de conectividad: {sanitize_error(exc)}")
        await rest.aclose()
        return 1

    # 2) Cobertura del allowlist con estados actuales
    states = await rest.get_all_states()
    present = [s for s in states if s.entity_id in enabled]
    missing = sorted(set(enabled) - {s.entity_id for s in present})
    show("entidades del allowlist presentes", f"{len(present)}/{len(enabled)}")
    print(
        f"   no presentes ahora: {len(missing)} (p. ej. {', '.join(missing[:5])})"
        if missing
        else "   allowlist completo en /api/states"
    )
    for entity_id in REPRESENTATIVE:
        sample = next((s for s in states if s.entity_id == entity_id), None)
        if sample is None:
            show(f"   {entity_id}", "AUSENTE")
            continue
        unit = sample.attributes.get("unit_of_measurement") or enabled[entity_id].unit or ""
        show(f"   {entity_id}", f"{sample.state} {unit}".strip())

    # 3) Histórico con end_time explícito en ventanas de 24 h
    end_utc = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    start_utc = end_utc - timedelta(days=days)
    print(f"== Histórico {days} día(s), ventanas de 24 h con end_time ==")
    for window_start in (start_utc + timedelta(hours=h) for h in range(0, days * 24, 24)):
        window_end = min(window_start + timedelta(hours=24), end_utc)
        try:
            history = await rest.get_history(window_start, window_end, HISTORY_ENTITIES)
        except HaConnectorError as exc:
            print(f"   ventana {window_start:%Y-%m-%dT%H}: error {sanitize_error(exc)}")
            continue
        for entity_id in HISTORY_ENTITIES:
            samples = history.get(entity_id, [])
            if samples:
                first, last = samples[0], samples[-1]
                show(
                    f"   {entity_id}",
                    f"{len(samples)} estados "
                    f"[{first.last_changed:%d/%m %H:%M} -> {last.last_changed:%d/%m %H:%M}Z]",
                )
            else:
                show(f"   {entity_id}", "sin datos en la ventana")

    # 4) Ingesta real (solo BD desechable local)
    if ingest:
        print("== Ingesta de prueba en BD desechable local ==")
        from app.core.db import build_db_engine, build_session_factory
        from app.ingestion.backfill import run_backfill
        from app.ingestion.poller import poll_once
        from app.repositories.catalog import (
            HOME_ASSISTANT_KEY,
            ensure_data_source,
            ensure_entities,
            entity_pks_by_id,
        )
        from app.repositories.ingestion import count_state_events

        engine = build_db_engine(settings)
        factory = build_session_factory(engine)
        async with factory() as db:
            source = await ensure_data_source(db, key=HOME_ASSISTANT_KEY, kind="home_assistant")
            await ensure_entities(db, source.id, specs)
            pks = await entity_pks_by_id(db, source.id)
            await db.commit()

            counts = await poll_once(rest, db, source.id, enabled, pks)
            show("sondeo (estados actuales)", counts)
            result = await run_backfill(
                rest,
                db,
                source.id,
                specs,
                start_utc=start_utc,
                end_utc=end_utc,
                chunk_hours=settings.ha_history_chunk_hours,
                entity_pks=pks,
            )
            show(
                f"backfill {days} día(s)",
                f"status={result.status} inserted={result.inserted} "
                f"duplicated={result.duplicated} chunks={result.chunks} "
                f"sin_historico={result.entities_without_history}",
            )
            total = await count_state_events(db)
            show("eventos en BD desechable", total)
        await engine.dispose()

    await rest.aclose()
    print("== Prueba terminada (sin escrituras en HA) ==")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=2, choices=range(1, 8))
    parser.add_argument("--ingest", action="store_true", help="ingesta en BD local desechable")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main(args.days, args.ingest)))
