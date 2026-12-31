# Modelo de datos (propuesta para migraciones Alembic)

Base personal_analytics, PostgreSQL 18, sin extensiones adicionales. PK bigint identity o UUID, FK explícitas, índices temporales; cantidades NUMERIC cuando sean acumulados, double precision para coordenadas; TIMESTAMPTZ para instantes y DATE para día civil. No guardar secretos en estas tablas salvo tokens OAuth cifrados con clave externa en fase posterior.

| Tabla | Campos principales y restricciones |
|---|---|
| data_sources | id, key UNIQUE, kind, enabled, config no secreta, last_success_at |
| entities | id, source_id FK, entity_id, role, unit, kind, valid_from, valid_to; UNIQUE(source_id, entity_id) |
| state_events | id, entity_id FK, occurred_at, received_at, state_raw, value_numeric nullable, unit, attributes JSONB allowlist, quality, fingerprint; UNIQUE(entity_id, fingerprint); index(entity_id, occurred_at). GPS no va en atributos aquí. |
| collection_runs | id, job_key, started_at, ended_at, status, counts, sanitized_error, cursor; índice job/time. |
| collection_cursors | source_id, stream UNIQUE con source, last_event_at, last_success_at, opaque_cursor |
| location_samples | id, observed_at, received_at, lat, lon, accuracy_m, speed_mps nullable, zone_keys, quality, source_id, fingerprint UNIQUE; índices fecha y lat/lon, CHECK rangos. TTL 7 días. |
| known_zones | id, key UNIQUE, radius_m, coordenadas privadas opcionales, source, enabled |
| detected_stops | id, started_at, ended_at, center_lat/lon, accuracy_m, samples_count, coverage, confidence, status, algorithm_version; FK opcional a visitas. |
| places | id, name, category, lat/lon, source (manual/osm), osm_type, osm_id, osm_version, tags permitidos, verified_at, active; UNIQUE(osm_type,osm_id) si no null. |
| place_candidates | stop_id, place_id, distance_m, score, reasons JSONB, source, rank; PK(stop_id,place_id). |
| visits | id, stop_id UNIQUE nullable, place_id nullable, started_at, ended_at, local_date, status (pending/probable/confirmed/discarded), confidence, manual_override, revision; índice(local_date,status). |
| place_corrections | id, visit_id/place_id, at, before JSONB, after JSONB, actor, reason; no sobrescribir historia. |
| osm_edit_proposals | id, place_id FK, kind, target_type/id/version, proposed_tags JSONB, approved_at, status, remote_changeset_id/note_id, sanitized_error; clave de idempotencia. |
| geocoding_cache | provider, request_key UNIQUE por provider, response JSONB mínimo, fetched_at, expires_at; no almacenar recorridos. |
| activity_daily | local_date PK, office nullable bool, remote_work nullable bool, pilates nullable bool, pilates_sessions nullable int, quality, evidence_refs mínimas, manual_override, revision |
| pilates_sessions | id, local_date, started_at, ended_at, confidence, manual_override, status; sin GPS exacto |
| climate_intervals | id, equipment_key, start/end, mode, validity, source refs, algorithm_version; no solapar para mismo equipo |
| energy_daily | local_date, metric_key, value_kwh nullable, coverage, quality, source_key, method_version, computed_at; PK(local_date,metric_key) |
| climate_daily | local_date, equipment_key, on_seconds nullable, energy_kwh nullable, was_on nullable, compressor_seconds nullable, coverage, quality; PK(local_date,equipment_key) |
| weather_daily | local_date, provider, dataset, station_id o grid_ref, mean/min/max °C, precipitation_mm, sunshine_seconds, radiation_mj_m2, humidity_mean_pct nullable, fetched_at, quality, revision; clave fecha/proveedor/dataset/referencia |
| daily_metrics | local_date, metric_key, numeric_value nullable, bool_value nullable, unit, quality, coverage, revision, computed_at; PK(local_date,metric_key); alternativa vista si duplica datos. |
| reports | id, report_type, period_start, period_end_exclusive, revision, data_snapshot JSONB, html/text, status, message_id, sent_at, error; único periodo/tipo para envío automático; revisiones sin reenvío. |
| settings | key PK, value JSONB no secreto, updated_at |
| users / sessions | autenticación de un usuario, password_hash robusto, sesión opaca/expiración, revocación |
| audit_events | id, at, actor, action, object_type/id, detalles mínimos |

No se persistirán duraciones de trabajo ni actividad de teclado. La permanencia en oficina se puede derivar temporalmente de estados de zona para tomar una decisión. Evitar duplicar coordenadas en backups, logs, atributos y snapshots. Paradas descartadas o sin resolver: eliminar coordenadas precisas al vencimiento salvo decisión expresa de conservar lugar; visitas confirmadas conservan local y fecha, no recorrido. Lugar privado que el usuario decida conservar se distingue de dato OSM.

## Contratos de persistencia
- Ingesta con upsert o insert on conflict; fingerprint canónico a partir de fuente, entidad, timestamp y contenido relevante. No deduplicar solo por valor.
- Valores originales inmutables salvo política de purga; cálculos reconstruibles mientras haya datos. Correcciones manuales tienen prioridad y auditabilidad.
- Control de reinicios de contadores por serie original; separar cambios de fuente y no aplicar deltas entre series diferentes.
- Para fechas locales calcular límites en Europe/Madrid y convertir a UTC; cobertura como duración observada / duración real (23, 24 o 25 h).
- Agregación semanal/mensual por consulta de días válidos, no por duplicación de tablas; mostrar cobertura y días ausentes.
- Migraciones incrementalmente, verificación en BD desechable y copia antes de ejecutar en producción. No usar drop/create ni reset de datos de Odoo.

## Calidad
Estados: observed (medición o estado fuente), derived (cálculo), estimated (inferencia), provisional (pendiente de conciliación), partial (cobertura incompleta), missing (sin dato), invalid (incoherencia), corrected (manual). Conservar flags combinables, coverage 0..1 cuando calculable y source/method. NULL significa ausencia, cero significa valor medido/calculado con evidencia.
