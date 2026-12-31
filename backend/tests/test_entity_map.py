"""Mapa declarativo de entidades (config/entities.example.json real).

Verifica las exclusiones de fase 1: sección personal (GPS) excluida, Kiosk
desactivado por defecto y helpers propuestos pendientes de verificación.
"""

from __future__ import annotations

import json

from app.ingestion.entity_map import load_entity_map
from tests.conftest import MAP_PATH

EXPECTED_SECTIONS = {
    "energy",
    "solar_kiosk",
    "climate",
    "water_heaters",
    "domestic_temperature",
    "climate_aggregate",
    "energy_helpers",
    "personal",
}


def _raw() -> dict:
    with MAP_PATH.open(encoding="utf-8") as handle:
        return json.load(handle)


def test_map_loads_all_sections():
    specs = load_entity_map(str(MAP_PATH))
    sections = {spec.section for spec in specs}
    assert sections == EXPECTED_SECTIONS


def test_personal_section_excluded_from_ingestion():
    specs = load_entity_map(str(MAP_PATH))
    personal = [spec for spec in specs if spec.section == "personal"]
    raw = _raw()["personal"]
    declared = sum(
        1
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
        )
        if raw.get(key)
    ) + len(raw.get("zones", {}))
    assert len(personal) == declared
    assert all(not spec.enabled for spec in personal)
    tracker = next(spec for spec in personal if spec.entity_id == raw["tracker"])
    assert "privacidad" in (tracker.note or "")


def test_kiosk_disabled_by_default_enabled_by_flag():
    raw_kiosk = list(_raw()["solar_kiosk"].values())
    default_specs = {spec.entity_id: spec for spec in load_entity_map(str(MAP_PATH))}
    for entity_id in raw_kiosk:
        assert entity_id in default_specs
        assert default_specs[entity_id].enabled is False

    enabled_specs = {
        spec.entity_id: spec for spec in load_entity_map(str(MAP_PATH), kiosk_enabled=True)
    }
    for entity_id in raw_kiosk:
        assert enabled_specs[entity_id].enabled is True


def test_verify_created_helpers_pending():
    pending = _raw()["energy_helpers"]["verify_created"]
    specs = {spec.entity_id: spec for spec in load_entity_map(str(MAP_PATH))}
    for entity_id in pending:
        assert specs[entity_id].enabled is False
        assert "verificar" in (specs[entity_id].note or "")


def test_no_duplicates_and_valid_kinds():
    specs = load_entity_map(str(MAP_PATH))
    ids = [spec.entity_id for spec in specs]
    assert len(ids) == len(set(ids))
    valid_kinds = {
        "sensor",
        "binary_sensor",
        "climate",
        "switch",
        "input_boolean",
        "person",
        "zone",
        "device_tracker",
    }
    assert all(spec.kind in valid_kinds for spec in specs)


def test_counts_match_declarations():
    specs = load_entity_map(str(MAP_PATH))
    assert len(specs) == 143
    assert sum(1 for spec in specs if spec.enabled) == 113


def test_loading_is_deterministic():
    first = [spec.entity_id for spec in load_entity_map(str(MAP_PATH))]
    second = [spec.entity_id for spec in load_entity_map(str(MAP_PATH))]
    assert first == second


def test_energy_roles_follow_unit_and_key():
    specs = {spec.entity_id: spec for spec in load_entity_map(str(MAP_PATH))}
    raw = _raw()
    assert specs[raw["energy"]["solar_power"]["id"]].role == "power"
    assert specs[raw["energy"]["solar_daily"]["id"]].role == "energy_daily"
    assert specs[raw["energy"]["grid_export_total"]["id"]].role == "energy_total"
    # Los agregados recalculados por HA son series derivadas, no contadores
    assert specs[raw["climate_aggregate"]].role == "energy_derived"
    assert specs["sensor.energia_total_vivienda"].role == "energy_derived"
    assert specs["sensor.energia_solar_autoconsumida_total"].role == "energy_derived"
