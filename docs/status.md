# Estado de partida · 31/12/2026

## Evidencia fase 1 (fundamentos e ingesta) · 31/12/2026

Código nuevo en rama local `feature/foundation` (sin push). Todo probado en el Mac personal contra PostgreSQL desechable y mocks sintéticos; **ningún contacto con HA real ni servicios del VPS**.

| Elemento | Estado | Evidencia y limitación |
|---|---|---|
| Monorepo backend | V | Python 3.13.18 (uv 0.14.0), fastapi 0.170.8, sqlalchemy 2.1.10 (+greenlet 3.5.6), alembic 1.20.1, psycopg 3.3.11, httpx 0.29.0, websockets 17.4, apscheduler 3.11.4, argon2-cffi 25.1.0; versiones exactas en backend/uv.lock. |
| Migración base | V | `alembic upgrade head` → `downgrade base` → `upgrade head` verificado contra postgres:18.7 desechable (7 tablas: data_sources, entities, state_events, collection_runs, collection_cursors, users, sessions). |
| Pruebas backend | V | 63 pruebas pytest pasando: T01 (end_time obligatorio, estado inicial), T02 (reingesta solapada sin duplicados por huella, cursor persistido, desorden reconciliado), T03 (401/429/timeout con error saneado, sin falsos ceros), T04 (día DST de 25 h del 25/10/2026, cruce de medianoche, sin doble conteo), T23 parcial (401 sin sesión, 403 sin CSRF, 429 por intentos, revocación; el 409 de revisión queda para fases 3+). Integración contra BD desechable; se omiten si no está disponible. |
| Conector HA | V/C | V: REST + WebSocket + backfill 7 días + sondeo 60 s + advisory lock de worker, todo contra mock sintético. C: pendiente única prueba de solo lectura contra HA real con autorización expresa del usuario. |
| API local | V | Smoke test real documentado: /health/live, /health/ready, login con cookie HttpOnly + CSRF, GET /api/v1/sources protegido, 401/403 correctos. Contrato {code,message,details}. |
| Catálogo de entidades | V | sync-entities: 143 declaradas, 113 habilitadas; personal/GPS excluido (14), Kiosk desactivado (6, `HA_KIOSK_ENABLED`), helpers propuestos pendientes (10). |
| Frontend | V | Vite 8.4.5, React 19.3.1, TypeScript 7.1.2, Tailwind 4.3.5, vitest 5.1.2, oxlint; lint/typecheck/test/build en verde; solo portada sin datos personales. Puerto 3000 (coincide con APP_BASE_URL). |
| Ruff | V | `ruff check .` y `ruff format --check .` sin errores (ruff 0.17.8). |

Limitaciones explícitas de fase 1 tras la prueba real: los 30.014 eventos ingestados viven en la BD desechable del Mac (se pierden al recrear); `location_samples` y tablas de fases 2+ no creadas a propósito; no se ha medido consumo de memoria del worker con carga continua; retención real del Recorder sin verificar más allá de 2 días.

### Prueba autorizada de solo lectura contra HA real · 31/12/2026 (~12:30–13:00 local)

Desde el Mac por LAN (HA_URL local documentada; token largo en `.env` chmod 600, nunca en repo ni chat). Script reutilizable: `backend/scripts/ha_readonly_smoke.py`. Sin escrituras en HA.

| Comprobación | Resultado |
|---|---|
| GET /api/ | 200 «API running.» con el token definitivo (el primero pegado era de otro servicio y daba 401). |
| Allowlist | 113/113 entidades presentes en `/api/states`. Mediodía soleado coherente: solar 1755 W, rendimiento total 21393,8 kWh, medidor 1543 W (exportación), importación total 8028,29 kWh, aire Charo off, termo azotea 2024,1 W, casa 15,72 °C. |
| Histórico 2 días (end_time, ventanas 24 h) | Ventana 29/12 sin datos para las 3 entidades Huawei probadas; ventana 30–31/12 correcta (309/496/133 estados). El histórico local parece empezar el 30/12 ~19:00 UTC: pendiente confirmar si coincide con la activación de la integración local (antes solo Kiosk). |
| Ingesta en BD desechable | Sondeo: 113 insertados, 791 excluidos del allowlist (personal incluida: 0 coordenadas y 0 eventos personales en BD, verificado por SQL). Backfill 2 días: 29.901 insertados, 0 duplicados, 38 pares entidad-ventana sin datos. Total 30.014 eventos. |
| Calidad en BD | unavailable/unknown persistidos tal cual (184, marcados missing/invalid, sin falsos ceros). Hallazgo: 238 counter_reset iniciales, de los que 236 eran sensores de plantilla recalculados por HA (`energia_total_vivienda`, `energia_solar_autoconsumida_total`) que bajan legítimamente → rol corregido a `energy_derived` con prueba nueva; termo azotea con 2 reinicios reales correctamente señalados. |

**Fase 1 queda entregada en código y validada contra HA real de solo lectura.** La captura continua (worker) queda pendiente de decisión: dónde ejecutarla (Mac de desarrollo o VPS tras fase 7) y con qué alcance.

## Evidencia fase 2 (energía y climatización) · 31/12/2026

Código en la misma rama `feature/foundation` (commits locales, sin push). Migración 0002 verificada `upgrade`/`downgrade` en PostgreSQL desechable.

| Elemento | Estado | Evidencia y limitación |
|---|---|---|
| Cálculos puros energía | V | T05 (S=0, R=-1421 -> import 1421, hogar 1421), T06 (P=12.8, I=5.2, X=3.2 -> C=14.8, A=9.6, 75 %, 64.86 %), T07 (reinicio sin delta gigante, cola sin datos no atribuida, NULL≠0), T08 (una sola producción por período, preferencia local, nunca suma). |
| Cálculos puros clima | V | T09 (horas-equipo vs unión de la casa; unavailable≠off, hueco sin inflar), T10 (compresor NULL siempre en fase 2, Hz>0 con W=0 no prueba). |
| Migración 0002 | V | energy_daily / climate_daily / climate_intervals creadas y revertidas en BD desechable; reconsolidación idempotente probada (upsert sin duplicados). |
| Consolidación | V | Job 00:30 Europe/Madrid en worker + CLI `consolidate --date`; contraste con helpers HA como métricas `helper_*` con fuente `ha_helper`, sin mezclar. |
| API | V | GET /api/v1/energy y /api/v1/climate autenticados; días sin datos listados como ausentes (value null, quality missing), nunca como cero; rango máximo 400 días. |
| Consolidación con datos reales | V/C | 30/12: cobertura 0.15 (captura empezó de tarde) -> import 2.92 kWh, producción 0, autoconsumo % NULL (P=0), todo marcado partial. 31/12 parcial (cov 0.74): producción 9.47 kWh, export 6.40, import 7.25, consumo 10.32, autoconsumo 32.42 %, autosuficiencia 29.75 %. Signos coherentes con medidor (exportación positiva); validación física formal con el usuario pendiente. |

### Incidente del 31/12 y correcciones derivadas (V)

Las pruebas de integración limpiaban la BD compartida con el worker real: perdieron el catálogo y las capturas del día (todo recuperable de HA). Correcciones aplicadas y probadas:
- **BD de pruebas aislada** (`personal_analytics_test`): la suite la crea y migra automáticamente; jamás toca la BD de captura. Verificado: la BD de captura conserva sus filas tras `pytest`.
- **Rollback obligatorio en rutas de error** del listener WS, sondeo y backfill: sin él la sesión quedaba en transacción abortada y fallaba en bucle (`InFailedSqlTransaction`).
- **Run fallido re-registrado tras rollback** (fila de error explícita, T03) y **re-sincronización de catálogo** del worker ante claves huérfanas (FK).
- Recuperación real: backfill repuso 80.733 eventos desde HA tras reiniciar el worker; captura continua y consolidación funcionando de nuevo.

Limitaciones de fase 2: compresor efectivo NULL hasta validación física; helpers `ha_helper` solo comparativos (sus contadores nacieron con la ingesta, sin histórico previo); la consolidación de 31/12 es parcial hasta el cierre del día; aún sin fase de informes ni UI de energía (fases 5-6).

## Evidencia fase 3 (actividad y movilidad) · 31/12/2026

Decisiones del usuario aplicadas: sección personal habilitada (GPS con TTL de 7 días confirmado), ingesta de `person`/`zone` (allowlist de atributos excluye lat/lon de `state_events`). OSM **desactivado** (`OSM_LOOKUP_ENABLED=false`): candidatos solo del catálogo local, sin consultas externas con ubicación.

| Elemento | Estado | Evidencia y limitación |
|---|---|---|
| Migraciones 0003/0004 | V | activity_daily, pilates_sessions, audit_events + location_samples, known_zones, detected_stops, places, place_candidates, visits, place_corrections; upgrade/downgrade verificado. |
| Clasificación de actividad | V | T11 (solo señal validada de 15 min marca el día), T12 (flag diario mera corroboración: restaurado no prueba nada), T13 (oficina y teletrabajo independientes, híbrido; sin cobertura -> desconocido NULL). PATCH con `expected_revision` -> 409 (T23 completo) y auditoría. |
| Ingesta GPS | V | Tracker redirigido a `location_samples` con huella idempotente; verificado por SQL que jamás llega a `state_events`; sin coordenadas en logs ni atributos. |
| Detección de paradas | V | T14 (tránsito no es parada; muestra única vieja no cuenta; 100 m queda pendiente de confianza baja), T15 (fragmentos fusionados; segunda visita solo con salida acreditada). Centro mediano, Haversine, cobertura y niveles de confianza. |
| Bandeja y locales | V | T16 (candidatos similares -> pendiente, sin autoconfirmar), T17 (crear local, confirmar visita con 409 por revisión, siguiente parada lo reconoce como probable). F07: punto aproximado redondeado, duración, razones. |
| Purga TTL | V | T24: GPS >7 días eliminado; paradas sin confirmar pierden precisión conservando fecha/duración; visitas confirmadas conservan el local. Job diario 04:30 + CLI. |
| Con datos reales (31/12) | V/C | GPS real desde 08:13 (Recorder no conserva más histórico del tracker): 138 muestras, precisión media 45 m. 7 paradas hoy: 4 excluidas por zona casa, **3 visitas pendientes** (12:44-13:07, 14:43-16:44, 17:01-18:18, confianza media). Actividad 31/12: `remote_work=True`, `office=False`, Pilates 0 (señal de teletrabajo presente hoy; **validar contigo**). 30/12: sin señal, `False/False`. |

Limitaciones de fase 3: T16 en su parte OSM (429/reintentos de proveedor externo) queda pendiente de la activación autorizada de OSM (fase 8); el `remote_work=True` de hoy requiere validación del usuario (cuenta profesional activa en el Mac); paradas históricas anteriores al 31/12 08:13 no recuperables (el Recorder del tracker no conserva más); pruebas de campo de precisión/frecuencia GPS pendientes (docs/testing.md).

## Evidencia fase 4 (meteorología) · 1/1/2027

| Elemento | Estado | Evidencia y limitación |
|---|---|---|
| Migración 0005 | V | `weather_daily` con procedencia (día, proveedor, dataset, rejilla/estación); upgrade/downgrade verificado. |
| Adaptador Open-Meteo | V | T19: arrays inconsistentes o fechas fuera de rango → rechazo completo; nulos por campo → día parcial (NULL, nunca cero); fechas ausentes → lista de ausentes; sol en segundos (horas solo en presentación). Rejilla real guardada como referencia. |
| AEMET | D/C | Cliente según contrato público (dos pasos con URL de datos, coma decimal, `Inap` → 0,0 observado, sol horas→segundos) probado con mocks; **desactivado hasta clave y estación confirmadas por el usuario** (no se inventan identificadores). Incidencia constatada el 1/1/2027: el portal OpenData sirve respuestas vacías (inicio: HTTP 200 con 0 bytes) y 502 persistente en el formulario «Obtención API Key» — coincide con el aviso de incidencias de sus novedades del 17/12/2026; reintentar más tarde. |
| T20 (parcial, sin correo) | V | La observación AEMET se añade sin borrar el reanálisis; re-fetch idéntico no sube revisión; la API prefiere observación con procedencia visible. La parte «sin correo duplicado» es de fase 6. |
| Job diario | V | Cron 05:30 Europe/Madrid (antes del informe 06:00) + CLI `sync-weather`; ventana reconsultable de 10 días, idempotente. |
| Con datos reales (1/1/2027) | V | Sincronización real Open-Meteo: 10 días (22–31/12) insertados, re-fetch → `unchanged=10` (idempotencia); rejilla 37.3638,−5.9761; p. ej. 31/12: media 10,8 °C, sol 8,8 h, radiación 10,03 MJ/m² — coherente con 9,47 kWh producidos ese día. Etiqueta `estimated` en todos (reanálisis, no estación). |

Limitaciones de fase 4: **F06 no completo** hasta confirmar estación AEMET, clave y condiciones (decisión del usuario); el sol del reanálisis aparece clavado en 8,8 h varios días (artefacto conocido de ERA5; la observación de estación será la referencia); sin atribución visual en UI (fase 5) ni informes (fase 6).

## Evidencia fase 5 (dashboard y PWA) · 1/1/2027

| Elemento | Estado | Evidencia y limitación |
|---|---|---|
| Backend de soporte (5a) | V | GET /api/v1/dashboard (resumen tipo daily-summary.example.json: energía, actividad, visitas, clima con horas-equipo vs unión, meteorología con procedencia; ausencias null), GET /api/v1/auth/session (recarga sin re-login), GET /api/v1/power (desglose instantáneo S/R/hogar con claves explícitas del mapa), GET /api/v1/settings solo lectura sin secretos. |
| Panel React | V | Vite 8.4.5 + React 19 + TS + Tailwind 4 + ECharts + Leaflet; navegación Inicio/Actividad/Energía/Visitas/Clima/Informes(fase 6)/Ajustes; login con guardián de sesión; bandeja de visitas con confirmar/descartar (409 visible y recarga), corrección manual de actividad con revisión esperada; mapa de parada con círculo de precisión y atribución OSM; badges de calidad, estados vacíos («sin datos» ≠ cero), es-ES, oscuro por `prefers-color-scheme`, exportación CSV/JSON local. |
| PWA (T25) | V | Manifest + iconos propios; service worker que **jamás intercepta /api ni /health** (verificado en E2E inspeccionando caches), shell con red-primero y estáticos stale-while-revalidate; offline muestra aviso sin fingir datos. Hallazgo documentado: los módulos de dev de Vite no son cacheables, por lo que el offline se prueba contra el build de producción (`vite preview`). |
| Playwright | V | 3 E2E contra backend real + BD de pruebas sembrada (script `seed_e2e.py`, datos sintéticos): T23 (sin sesión, login y cero dato privado en DOM), flujo bandeja, T25 (SW activo, sin /api en cachés, offline → banner). Requiere compose.dev.yaml activo. |
| Panel con datos reales | V | Levantado en local (API :8901 contra BD de captura + panel :3000) con los datos reales de 30-31/12: energía, clima, actividad y 3 visitas pendientes de revisar. |

Limitaciones de fase 5: Informes es placeholder hasta fase 6; Ajustes es de solo lectura (la edición de umbrales llega con la fase de informes); la validación de accesibilidad es básica (navegación con teclado y etiquetas; falta auditoría con lector de pantalla); Grafana no incorporado (opcional y no requerido).

## Evidencia fase 6 (informes) · 1/1/2027

| Elemento | Estado | Evidencia y limitación |
|---|---|---|
| Migración 0006 | V | `reports` (único por tipo/periodo, revisión +1 al regenerar) y `app_settings` (preferencias editables). Reversible. |
| Plantillas Jinja2 | V | Diario (KPIs por día) y semanal (ratios ponderados por totales, no medias simples). ES, es-ES con coma decimal, sin coordenadas ni recorridos, texto plano accesible como alternativa. |
| T20 completo | V | La observación AEMET actualiza la métrica sin borrar reanálisis; el informe regenerado sube `revision` sin reenvío. |
| T21 | V | Una intención de envío por periodo: segunda llamada devuelve `already_sent` sin reenviar. Error tras aceptar el mensaje → estado `uncertain` revisable. Envío desactivado por defecto (403 `reports_disabled`) hasta la prueba autorizada. |
| T22 | V | IA opcional: recibe solo el JSON agregado (sin PII ni coordenadas); el párrafo se **valida cifra a cifra** contra los agregados — si inventa un número, se rechaza y el informe determinista se genera igualmente. Timeout de IA → fallback sin párrafo. |
| API | V | GET /reports (historial), GET /reports/{id} (html+texto), POST /reports/preview (sin persistir), POST /reports/generate (persiste sin enviar), POST /reports/{id}/send (403 hasta autorización). |
| Jobs del worker | V | Diario 06:00 Europe/Madrid (día anterior) y semanal lunes 06:00 (semana ISO anterior): **solo generación**, sin envío automático. |
| Panel | V | Pantalla Informes con fecha, vista previa inline (iframe sandbox), historial con estado y botón enviar (muestra el motivo del 403 en un aviso claro). |
| Con datos reales | V | Informe diario del 31/12 generado (rev 0 → rev 1 al regenerar), con las cifras reales del día: 9,47 kWh producidos, 12,58 importados, consumo 15,65, autoconsumo 32,42 %, remote_work=true, 3 visitas pendientes, 10,8 °C de media (reanálisis). |

Limitaciones de fase 6: el **envío SMTP real** está desactivado hasta que el usuario configure credenciales (`SMTP_*`, `REPORT_FROM/TO`) y autorice una única prueba; la IA de narración está desactivada (`AI_ENABLED=false`) hasta que el usuario elija proveedor (recomendación: Gemini Flash vía AI Studio, capa gratuita) — el informe determinista funciona sin ella; el horario de informe es editable en BD (`app_settings`) pero la UI de edición llega con la fase 7.

## Evidencia fase 7 (producción) · 1/1/2027 — preparación

| Elemento | Estado | Evidencia y limitación |
|---|---|---|
| Dockerfiles | V | Backend: multi-stage Python 3.13 + uv, imports verificados en contenedor. Frontend: build Node 24 → Nginx 1.27 con proxy `/api` + `/health`, CSP, sin caché privada; estáticos verificados (200 en web/manifest/sw.js). |
| compose.yaml producción | V | pah-api (healthcheck), pah-worker (solo ingesta, sin puertos), pah-web (estáticos + proxy, labels Traefik `pah.juanlu.org` con certresolver `le`); redes externas `pah_backend` + `proxy` declaradas. Validado con `config --quiet`. |
| Scripts | V | `deploy.sh` (verifica redes → migración → build → up → health → TLS → backup inicial), `backup.sh` (pg_dump formato custom, purga previa de coordenadas, cifrado opcional con `age`, rotación 30 días, rclone externo opcional), `restore-test.sh` (T26), `rollback.sh` (detener → git checkout → rebuild → restaurar BD opcional → up; nunca toca Odoo). |
| T26 (restauración) | V | Probado contra BD desechable local: dump de 107.786 eventos restaurado en `personal_analytics_restore_test`, recuentos verificados (state_events, energy_daily, activity_daily, visits, reports, weather_daily), BD de prueba borrada. |
| .env.production.example | V | Plantilla completa de todos los campos necesarios en el VPS (sin secretos); documentación de despliegue en README. |
| Aislamiento | V | Compose solo declara servicios PAH; `postgres18` se referencia por DNS de red `pah_backend`, nunca se declara como servicio; ningún comando del script toca el stack de Odoo. |

**Ejecución en el VPS**: pendiente de acceso SSH (el usuario puede ejecutar `deploy.sh` o dar acceso). Requisitos verificados según docs/deployment.md: redes `pah_backend` y `proxy` existentes, PostgreSQL 18.7 en `postgres18` con BD `personal_analytics` y rol `pah_app` ya configurados.

## Estado de partida · 31/12/2026

Leyenda: **V** probado con salida/captura aportada; **C** configurado, pendiente de validación funcional; **D** diseñado; **P** pendiente. No confundir disponibilidad de una entidad con precisión o cobertura.

| Bloque | Estado | Evidencia y limitación |
|---|---|---|
| HA API desde VPS | V | GET /api/ respondió API running; lectura de potencia solar 0,18 kW. HTTPS remoto ya existente; URL/token quedan fuera del repo. |
| Histórico HA | V | 135 cambios del contador Kiosk, 23–30/12; intervalo explícito end_time. No prueba retención mayor ni histórico local Huawei. |
| Huawei local | V/C | SUN2000-4KTL-L1 firmware V200R001C00SPC130, medidor DDSU666-H, sin batería; HA en Raspberry Pi con Ethernet doméstico y Wi-Fi directa a 192.168.200.1:6607. Puerto probado y entidades leídas; estabilidad prolongada pendiente. HACS y Huawei Solar 2.3.4 instalados. |
| Panel energía | V/C | Importación/exportación, potencia invertida, solar local, consumo calculado por HA; flujo nocturno coherente, 1.403 W. Falta prueba diurna y validar resultados diarios. |
| Paquete energia_hogar.yaml | C | Sensores base: 8/10 con datos, producción/exportación diaria inicialmente unknown. Se propuso ampliación diaria/mensual/anual; verificar las 20 entidades tras cambios. |
| Climatización | C | 21/21 entidades creadas: 9 con valor y 12 contadores unknown. Modos y acumulados comprobados; compresor no validado, W y A a cero incluso con incrementos de energía. |
| Termos | C | Dos medidores; termo patio potencia aparentemente antigua y contador cero, no fiable todavía. |
| Geolocalización | C | Pixel pasó de unknown a home; precisión 100 m en interiores; zonas Casa 100 m, Trabajo 100 m, Pilates 50 m. Falta validar en exterior, segundo plano, datos móviles y nombres de estado de zonas. |
| Actividad personal | C | 8/8 entidades encontradas, contador casa 0,02 h. No confirma todavía visitas reales. |
| Teletrabajo | C | LaunchDaemon cada 60 s, webhook local HTTP puerto 80. HA recibe off desde usuario personal; indicador diario quedó on, posible prueba previa o estado restaurado sin confirmar. Validar secuencia y reinicio; no asumir que registro de ese día sea correcto. |
| Visitas y edición OSM | D | Flujo acordado, ningún backend implementado. Precisión de 100 m obliga a revisión. |
| Meteorología | V/C | Open-Meteo archive respondió 20 días del 1 al 20/12/2026 con medias/máx/mín, lluvia, sol en segundos y radiación. No son observaciones instrumentales. AEMET aún pendiente. |
| VPS | V | srv2247560, Ubuntu 26.04.1 LTS, 2 vCPU, 7,7 GiB RAM (5,7 disponibles en prueba), 96 GB disco (76 libres), sin swap; Docker 29.10.1 y Compose v5.8.1. |
| PostgreSQL | V | postgres18 versión 18.7, BD personal_analytics propietaria pah_app, UTF-8, TimeZone Europe/Madrid, PUBLIC revocado; conexión desde contenedor temporal exitosa. PostGIS no disponible. |
| Redes | V/C | pah_backend creada y conectada manualmente a postgres18; odoo_backend conservada; compose de Odoo editado y config --quiet correcto. Persistencia efectiva tras futura recreación no probada; no recrear ahora. |
| Desarrollo y UI | D | OpenCode personal elegido; monorepo, backend, PWA, DB migrations y correos aún sin implementar. |
| Git, DNS, SMTP, IA | P | Confirmar repositorio privado personal, dominio PAH, acceso seguro, remitente/destinatario, proveedor/modelo de IA y presupuesto. |

## Acciones abiertas prioritarias
- **Fases 1-6 cerradas** en código con pruebas y validación contra datos reales; repositorio remoto activo en GitHub (push con permiso). Worker activo con los nueve jobs (sondeo, WS, backfill, consolidación, paradas, purga, clima, informe diario y semanal — generación sin envío).
- **Para el usuario**: configurar SMTP en `.env` (Gmail con contraseña de aplicación) y autorizar una única prueba de envío; decidir proveedor de IA (recomendado: Gemini Flash vía AI Studio, capa gratuita) si quiere narración en los informes.
- AEMET: su portal seguía caído a las 10:13 UTC del 1/1 (timeout en el formulario, portada con 0 bytes); reintentar la clave API cuando se recupere y elegir estación de Sevilla.
- Confirmar 24–48 h de estabilidad Huawei; el comedor consume con modo off (1,83 kWh el 31/12) y el compresor sigue sin validar (sensores W/A a cero con acumuladores subiendo).
- **Fase 7 (producción)**: desplegar el worker al VPS (decisión confirmada), dominio `pah.juanlu.org` vía Traefik, backups + restore (T26), Uptime Kuma, revisión de aislamiento `pah_app`.
- Validar teletrabajo con 15 minutos continuos, cambio de usuario, pérdida de señal, reinicio y medianoche.
- Medir frecuencia/precisión GPS fuera de casa, sin compartir coordenadas en chat.
- Verificar aislamiento del rol pah_app respecto a bases de Odoo; rotar credenciales débiles del ERP en mantenimiento separado.
- Verificar fuente AEMET, estación representativa, clave y condiciones; decidir si se admite reanálisis como sustituto etiquetado.
- Activar consultas externas de paradas únicamente tras aprobar política de privacidad y proveedor; edición OSM desactivada hasta fase correspondiente.
- No confundir un hito de preparación con código implementado.
