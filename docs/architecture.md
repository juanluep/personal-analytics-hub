# Arquitectura técnica

## Decisiones
Monorepo privado en GitHub personal. OpenCode en Mac personal, con proveedor personal intercambiable. Producción VPS srv2247560. Reutilizar PostgreSQL 18, Traefik, Dozzle, Uptime Kuma y Portainer. No reutilizar Hermes para acceder a secretos ni datos. No n8n, Redis, PostGIS ni Kubernetes en MVP (reducir carga). Grafana se mantiene opcional; React es la interfaz principal.

~~~mermaid
flowchart TD
  P[Pixel Companion] --> HA[Home Assistant OS]
  M[Mac: webhook local] --> HA
  H[Huawei y medidor] --> HA
  HA --> W[PAH worker: REST y WebSocket]
  O[OSM geodatos] <--> W
  A[AEMET / Open-Meteo] --> W
  W --> DB[(PostgreSQL 18: personal_analytics)]
  API[FastAPI] <--> DB
  UI[React PWA] <--> API
  T[Traefik HTTPS privado/autenticado] --> UI
  W --> R[Informes Jinja2]
  R --> SMTP[SMTP]
  R -. agregados opcionales .-> AI[Proveedor IA personal]
~~~

## Componentes
- API FastAPI + Pydantic: uso interactivo autenticado, lectura de métricas y mutaciones de revisión. ORM SQLAlchemy 2 y Alembic.
- Worker Python 3.13 + APScheduler (una instancia; bloqueo de base de datos para tareas únicas). Adquisición, conciliación, detección, consolidación, purga, informes.
- Frontend React, TypeScript, Vite, Tailwind, ECharts, Leaflet. En producción servir estáticos y API bajo mismo origen mediante proxy. Sin tokens de HA en navegador.
- Base de datos normalizada y vistas/API de agregación. Sin PostGIS de momento; Haversine con preselección por caja geográfica.
- Adaptadores HTTPX / WebSocket, SMTP y LLM opcional; tiempos límite, reintentos exponenciales con jitter, límites de consumo, circuit breaker simple.

## Ingestión
1. Al iniciar, verificar conectividad y esquema del mapa de entidades, sin accionar dispositivos.
2. WebSocket /api/websocket, autenticación token, subscribe_events de state_changed; filtrar allowlist antes de persistir. Registrar instante de origen y de recepción. Para GPS, considerar cambios de atributos aunque state no cambie.
3. REST /api/states y /api/history/period/<inicio ISO> con filter_entity_id y end_time explícito; no omitir atributos de GPS/climate, no restringir a cambios significativos. La respuesta es lista por entidad. Dividir en ventanas de 24 h, paginar por ventanas y deduplicar solapamientos, incluyendo estado inicial.
4. Backfill inicial de 7 días basado en prueba del Kiosk, limitar al histórico disponible. Recuperar huecos tras desconexión a partir del cursor persistido; no suponer que HA conserva todo. Evaluar estadísticas a largo plazo mediante WebSocket de Recorder (contrato por verificar según versión).
5. Sondeo de estados cada 60 s (configurable), sin fabricar muestras GPS nuevas si la marca de origen no cambia, sin duplicar reportes. Temperaturas/energía archivadas con granularidad inicial hasta 15 min cuando proceda; eventos de modo conservados completos; potencias pueden almacenarse a 1–5 min si la fuente lo permite.
6. Guardar data quality, valores originales, unidad y normalización. Detectar unavailable/unknown, huecos, contradicciones, reinicios, timestamps fuera de orden y cambio de fuente.
7. Jobs: consolidación a las 00:30 local y recomputación antes del informe 06:00; REST backfill periódico; meteorología diaria y reintento de últimos 10 días; OSM solo al cerrar parada o petición manual; limpieza diaria de coordenadas; resumen semanal lunes 06:00.
8. Idempotencia por clave lógica y transacciones. No hacer llamadas externas dentro de transacciones de larga duración. Métricas versionadas; informes con clave única periodo/tipo y estado de entrega incierto revisable.

## Estructura objetivo (a desarrollar)
~~~
backend/
  app/
    api/ core/ models/ schemas/ repositories/
    connectors/{home_assistant,weather,osm}/
    analytics/{energy,climate,mobility,activities}/
    reports/ ai/ workers/
  migrations/ tests/ Dockerfile pyproject.toml
frontend/
  src/{pages,components,features,api}/
  tests/ Dockerfile package.json
config/
  entities.example.json
scripts/
  deploy.sh backup.sh restore-test.sh
compose.yaml
compose.dev.yaml
docs/
~~~
No se incluyen contenedores ejecutables todavía: la fase inicial generará archivos y lockfiles con versiones verificadas. No se anticipa una API externa de control de HA.

## Rendimiento
Servidor de 2 vCPU con otros servicios. Estimación inicial adicional 400–900 MB para worker, API y UI (sin Grafana), medir límites reales. Usar consultas paginadas, índices, caché y jobs pequeños; no ejecutar LLM local pesado en ese VPS.
