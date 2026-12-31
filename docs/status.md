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
- **Fase 1 cerrada**: prueba de solo lectura contra HA real completada (ver arriba). Siguiente decisión: arrancar captura continua (worker en Mac o esperar al VPS de fase 7) para no perder registros; el histórico local Huawei parece empezar el 30/12 ~19:00 UTC, confirmar causa.
- Confirmar 24–48 h de estabilidad Huawei y los contadores de energía/climatización al cruzar el cambio de día/año.
- Validar teletrabajo con 15 minutos continuos, cambio de usuario, pérdida de señal, reinicio y medianoche.
- Medir frecuencia/precisión GPS fuera de casa, sin compartir coordenadas en chat.
- Verificar aislamiento del rol pah_app respecto a bases de Odoo; rotar credenciales débiles del ERP en mantenimiento separado.
- Verificar fuente AEMET, estación representativa, clave y condiciones; decidir si se admite reanálisis como sustituto etiquetado.
- Activar consultas externas de paradas únicamente tras aprobar política de privacidad y proveedor; edición OSM desactivada hasta fase correspondiente.
- No confundir un hito de preparación con código implementado.
