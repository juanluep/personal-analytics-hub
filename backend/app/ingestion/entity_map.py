"""Mapa declarativo de entidades (``config/entities.example.json``).

Reglas de fase 1 (docs/roadmap.md y docs/security.md):
- La sección ``personal`` (GPS/zonas) queda excluida de la ingesta hasta que
  el usuario confirme la política de privacidad y el TTL de 7 días.
- ``solar_kiosk`` es fuente secundaria de nube: presente en el catálogo,
  desactivada por defecto.
- ``energy_helpers.verify_created`` corresponde a entidades propuestas cuya
  creación en HA está pendiente de verificar: desactivadas.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

PERSONAL_EXCLUDED_NOTE = "fase 3: excluida hasta confirmar privacidad y TTL de coordenadas (7 días)"
KIOSK_DISABLED_NOTE = "fuente secundaria de nube; desactivada por defecto"
KIOSK_ENABLED_NOTE = "fuente secundaria de nube; no mezclar con Huawei local"
VERIFY_CREATED_NOTE = "entidad propuesta; pendiente verificar creación y valor en HA"

CLIMATE_SOURCE_ROLES: dict[str, tuple[str, str]] = {
    "consumo_total_de_energia": ("energy_total", "kWh"),
    "consumo_de_energia_actual": ("energy_unverified", "kWh"),
    "potencia_en_tiempo_real": ("power", "W"),
    "potencia_del_compresor": ("power", "W"),
    "frecuencia_del_compresor": ("frequency", "Hz"),
    "frecuencia_objetivo_del_compresor": ("frequency", "Hz"),
    "corriente_del_compresor": ("current", "A"),
    "tension_del_compresor": ("voltage", "V"),
    "temperatura_interior": ("temperature", "°C"),
    "temperatura_exterior": ("temperature", "°C"),
    "temperatura_exterior_2": ("temperature", "°C"),
    "temperatura_del_serpentin_interior": ("temperature", "°C"),
    "temperatura_de_la_tuberia_de_descarga": ("temperature", "°C"),
    "velocidad_del_ventilador_interior": ("fan_speed", "rpm"),
    "velocidad_objetivo_del_ventilador_interior": ("fan_speed", "rpm"),
}


@dataclass(frozen=True, slots=True)
class EntitySpec:
    """Entidad declarada con su papel interno y su estado de ingesta."""

    entity_id: str
    role: str
    unit: str | None
    kind: str
    section: str
    enabled: bool
    note: str | None = None


def _kind_of(entity_id: str) -> str:
    return entity_id.split(".", 1)[0]


def _energy_role(key: str, unit: str) -> tuple[str, str]:
    if unit == "W":
        return "power", "W"
    # kWh: distinguir acumulado total de contador diario que se reinicia
    if "daily" in key or "diario" in key:
        return "energy_daily", "kWh"
    return "energy_total", "kWh"


# Sensores calculados por HA (plantillas del paquete energia_hogar): su valor
# puede disminuir legítimamente al recalcular; no son contadores físicos y no
# se marcan como reinicio (hallazgo de la ingesta real del 31/12/2026).
DERIVED_TEMPLATE_IDS = frozenset(
    {
        "sensor.energia_total_vivienda",
        "sensor.energia_solar_autoconsumida_total",
        "sensor.energia_climatizacion_total",
    }
)


def _helper_role(entity_id: str) -> tuple[str, str | None]:
    if entity_id in DERIVED_TEMPLATE_IDS:
        return "energy_derived", "kWh"
    lowered = entity_id.lower()
    if "potencia" in lowered or "excedente" in lowered:
        return "power", "W"
    if "porcentaje" in lowered:
        return "percent", "%"
    if "_diaria" in lowered or "_diario" in lowered:
        return "energy_daily", "kWh"
    if "_mensual" in lowered:
        return "energy_monthly", "kWh"
    if "_anual" in lowered:
        return "energy_yearly", "kWh"
    return "energy_total", "kWh"


def _build_specs(data: dict, *, kiosk_enabled: bool) -> list[EntitySpec]:
    specs: list[EntitySpec] = []

    # Energía Huawei local: fuente principal
    for key, entry in data.get("energy", {}).items():
        entity_id = entry["id"]
        role, unit = _energy_role(key, entry.get("unit", ""))
        specs.append(EntitySpec(entity_id, role, unit, _kind_of(entity_id), "energy", True, None))

    # Kiosk (nube): fuente secundaria, controlada por HA_KIOSK_ENABLED
    kiosk_section = data.get("solar_kiosk", {})
    kiosk_specs: list[EntitySpec] = []
    for key, entity_id in kiosk_section.items():
        if "power" in key:
            role, unit = "power", "kW"
        else:
            role, unit = "energy_total", "kWh"
        kiosk_specs.append(
            EntitySpec(
                entity_id,
                role,
                unit,
                _kind_of(entity_id),
                "solar_kiosk",
                kiosk_enabled,
                KIOSK_ENABLED_NOTE if kiosk_enabled else KIOSK_DISABLED_NOTE,
            )
        )
    specs.extend(kiosk_specs)

    # Climatización: climate + sensores por prefijo + auxiliares
    for equipment, entry in data.get("climate", {}).items():
        mode_id = entry["mode"]
        specs.append(
            EntitySpec(mode_id, "hvac_state", None, _kind_of(mode_id), "climate", True, None)
        )
        for suffix, entity_id in entry.get("sources", {}).items():
            role, unit = CLIMATE_SOURCE_ROLES[suffix]
            specs.append(
                EntitySpec(entity_id, role, unit, _kind_of(entity_id), "climate", True, None)
            )
        on_id = entry.get("on")
        if on_id:
            specs.append(EntitySpec(on_id, "binary", None, _kind_of(on_id), "climate", True, None))
        hours_id = entry.get("hours_daily")
        if hours_id:
            specs.append(
                EntitySpec(hours_id, "hours_daily", "h", _kind_of(hours_id), "climate", True, None)
            )
        for period, helper_id in entry.get("energy_helpers", {}).items():
            role = {
                "diaria": "energy_daily",
                "mensual": "energy_monthly",
                "anual": "energy_yearly",
            }[period]
            specs.append(
                EntitySpec(helper_id, role, "kWh", _kind_of(helper_id), "climate", True, None)
            )
        del equipment

    # Termos: solo lectura, el de patio sigue pendiente de validación física
    for name, entry in data.get("water_heaters", {}).items():
        energy_id = entry.get("energy")
        if energy_id:
            specs.append(
                EntitySpec(
                    energy_id,
                    "energy_total",
                    "kWh",
                    _kind_of(energy_id),
                    "water_heaters",
                    True,
                    None,
                )
            )
        power_id = entry.get("power")
        if power_id:
            specs.append(
                EntitySpec(power_id, "power", "W", _kind_of(power_id), "water_heaters", True, None)
            )
        switch_id = entry.get("switch_read_only")
        if switch_id:
            specs.append(
                EntitySpec(
                    switch_id, "binary", None, _kind_of(switch_id), "water_heaters", True, None
                )
            )
        del name

    # Temperaturas domésticas (no sustituyen a la oficial de Sevilla)
    for entity_id in data.get("domestic_temperature", []):
        specs.append(
            EntitySpec(
                entity_id,
                "temperature",
                "°C",
                _kind_of(entity_id),
                "domestic_temperature",
                True,
                None,
            )
        )

    # Agregado de climatización: suma recalculada de contadores por equipo
    aggregate_id = data.get("climate_aggregate")
    if aggregate_id:
        specs.append(
            EntitySpec(
                aggregate_id,
                "energy_derived",
                "kWh",
                _kind_of(aggregate_id),
                "climate_aggregate",
                True,
                None,
            )
        )

    # Helpers PAH de energía: existentes activos; propuestas pendientes
    helpers = data.get("energy_helpers", {})
    for entity_id in helpers.get("existing", []):
        role, unit = _helper_role(entity_id)
        specs.append(
            EntitySpec(entity_id, role, unit, _kind_of(entity_id), "energy_helpers", True, None)
        )
    for entity_id in helpers.get("verify_created", []):
        role, unit = _helper_role(entity_id)
        specs.append(
            EntitySpec(
                entity_id,
                role,
                unit,
                _kind_of(entity_id),
                "energy_helpers",
                False,
                VERIFY_CREATED_NOTE,
            )
        )

    # Actividad personal: EXCLUIDA en fase 1 (GPS/privacidad)
    personal = data.get("personal", {})
    for key in (
        "tracker",
        "person",
        "home",
        "office",
        "pilates",
        "away",
        "home_daily_hours",
        "pilates_daily_hours",
        "professional_mac",
        "remote_work_now",
        "remote_work_today",
    ):
        value = personal.get(key)
        if isinstance(value, str):
            specs.append(
                EntitySpec(
                    value,
                    "personal",
                    None,
                    _kind_of(value),
                    "personal",
                    False,
                    PERSONAL_EXCLUDED_NOTE,
                )
            )
        elif isinstance(value, dict) and "id" in value:
            specs.append(
                EntitySpec(
                    value["id"],
                    "personal",
                    None,
                    _kind_of(value["id"]),
                    "personal",
                    False,
                    PERSONAL_EXCLUDED_NOTE,
                )
            )
    for zone in personal.get("zones", {}).values():
        zone_id = zone.get("id")
        if zone_id:
            specs.append(
                EntitySpec(
                    zone_id,
                    "personal",
                    None,
                    _kind_of(zone_id),
                    "personal",
                    False,
                    PERSONAL_EXCLUDED_NOTE,
                )
            )

    # Orden determinista: sección declarada, luego entity_id
    section_order = {
        "energy": 0,
        "solar_kiosk": 1,
        "climate": 2,
        "water_heaters": 3,
        "domestic_temperature": 4,
        "climate_aggregate": 5,
        "energy_helpers": 6,
        "personal": 7,
    }
    specs.sort(key=lambda spec: (section_order[spec.section], spec.entity_id))
    return specs


def load_raw_map(path: str | Path) -> dict:
    """Carga el JSON crudo del mapa con resolución de ruta y validación."""
    map_path = _resolve_map_path(path)
    with map_path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if data.get("version") != 1:
        raise ValueError(f"Versión de mapa no soportada en {map_path}")
    return data


def _resolve_map_path(path: str | Path) -> Path:
    map_path = Path(path)
    if not map_path.is_absolute():
        for candidate in (map_path, Path("..") / map_path, Path.cwd().parent / map_path):
            if candidate.exists():
                return candidate
    return map_path


def load_entity_map(path: str | Path, *, kiosk_enabled: bool = False) -> list[EntitySpec]:
    """Carga el mapa declarativo y devuelve las especificaciones de fase 1.

    El fichero debe existir y ser válido; no se inventan entidades.
    """
    data = load_raw_map(path)
    specs = _build_specs(data, kiosk_enabled=kiosk_enabled)
    seen: set[str] = set()
    for spec in specs:
        if spec.entity_id in seen:
            raise ValueError(f"Entidad duplicada en el mapa: {spec.entity_id}")
        seen.add(spec.entity_id)
    return specs
