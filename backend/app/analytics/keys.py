"""Resolución de claves lógicas del mapa para la consolidación (fase 2).

Nada de identificadores hardcodeados fuera del mapa declarativo: las
entidades se localizan por su posición en ``config/entities.example.json``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.ingestion.entity_map import load_raw_map


@dataclass(frozen=True, slots=True)
class EquipmentKeys:
    """Entidades de un equipo de climatización."""

    mode: str
    counter: str


@dataclass(frozen=True, slots=True)
class ActivityKeys:
    """Entidades de señal de actividad (fase 3a)."""

    office: str
    pilates: str
    remote_now: str
    remote_today: str


@dataclass(frozen=True, slots=True)
class AnalyticsKeys:
    """Claves lógicas usadas por la consolidación diaria."""

    solar_total: str
    grid_import_total: str
    grid_export_total: str
    solar_power: str
    grid_power: str
    kiosk_day_energy: str | None
    helper_daily: dict[str, str]  # import/export/production -> entity_id
    climate: dict[str, EquipmentKeys]  # equipo -> claves
    activity: ActivityKeys

    def all_entity_ids(self) -> list[str]:
        ids = [
            self.solar_total,
            self.grid_import_total,
            self.grid_export_total,
            self.solar_power,
            self.grid_power,
        ]
        ids.extend(self.helper_daily.values())
        for equipment in self.climate.values():
            ids.extend((equipment.mode, equipment.counter))
        if self.kiosk_day_energy:
            ids.append(self.kiosk_day_energy)
        ids.extend(
            (
                self.activity.office,
                self.activity.pilates,
                self.activity.remote_now,
                self.activity.remote_today,
            )
        )
        return ids


def load_analytics_keys(map_path: str | Path) -> AnalyticsKeys:
    """Construye las claves a partir del mapa declarativo."""
    raw = load_raw_map(str(map_path))

    energy = raw["energy"]
    kiosk_day = raw.get("solar_kiosk", {}).get("total_current_day_energy")

    helpers = {
        "import": "sensor.energia_importada_diaria",
        "export": "sensor.energia_exportada_diaria",
        "production": "sensor.energia_producida_diaria",
    }
    existing = set(raw.get("energy_helpers", {}).get("existing", []))
    helper_daily = {key: eid for key, eid in helpers.items() if eid in existing}

    climate: dict[str, EquipmentKeys] = {}
    for equipment, entry in raw.get("climate", {}).items():
        counter = entry["sources"].get("consumo_total_de_energia")
        if counter:
            climate[equipment] = EquipmentKeys(mode=entry["mode"], counter=counter)

    personal = raw.get("personal", {})
    activity = ActivityKeys(
        office=personal["office"],
        pilates=personal["pilates"],
        remote_now=personal["remote_work_now"],
        remote_today=personal["remote_work_today"],
    )

    return AnalyticsKeys(
        solar_total=energy["solar_total"]["id"],
        grid_import_total=energy["grid_import_total"]["id"],
        grid_export_total=energy["grid_export_total"]["id"],
        solar_power=energy["solar_power"]["id"],
        grid_power=energy["grid_power"]["id"],
        kiosk_day_energy=kiosk_day,
        helper_daily=helper_daily,
        climate=climate,
        activity=activity,
    )
