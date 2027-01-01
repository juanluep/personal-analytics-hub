# Personal Analytics Hub (PAH)

Proyecto personal de Juanlu Estévez. Especificación inicial v0.1 · 31/12/2026.

PAH centraliza datos de Home Assistant, actividad personal, energía y meteorología de Sevilla para consultar un dashboard privado y recibir resúmenes diarios y semanales en castellano de España. El objetivo es registrar hábitos y tendencias, no controlar la productividad laboral.

**Estado:** paquete de arranque documental, no una aplicación ejecutable. La infraestructura de base y varias integraciones de Home Assistant ya existen. El software se desarrollará con OpenCode, usando cuentas personales. No se utilizarán Codex, credenciales ni repositorios de trabajo.

## Indicadores esenciales
1. Clasificación diaria: oficina, teletrabajo, ambos, ninguno observado o desconocido.
2. Asistencia a Pilates y número de sesiones.
3. Visitas a bares, restaurantes y cafeterías, incluidas las dudosas para revisión.
4. Si se ha encendido el aire acondicionado, tiempo encendido por equipo y consumo.
5. Producción fotovoltaica, consumo de la vivienda y balance con la red.
6. Temperatura media diaria de Sevilla, con fuente y método identificados.

## Cómo empezar en el Mac personal
1. Descomprimir este ZIP en una carpeta de proyectos propia y entrar en `personal-analytics-hub`.
2. Revisar `AGENTS.md`, `docs/roadmap.md` y `docs/status.md`.
3. Inicializar Git y crear un repositorio **privado** en la cuenta personal, no en la organización profesional.

~~~
git init -b main
git add .
git commit -m "docs: especificacion inicial de PAH"
~~~

4. Instalar o abrir OpenCode desde la cuenta personal (documentación: https://opencode.ai/docs/). Verificar `opencode --version`; si no está instalado, seguir la instalación oficial. Configurar el proveedor de IA personal elegido dentro de OpenCode. No incorporar claves al repositorio.
5. Ejecutar `opencode` en la raíz y pegar la petición de `docs/opencode-start.md`. El primer trabajo será construir una base mínima con pruebas, no desplegar en producción.
6. Cuando exista código, preparar el entorno local con PostgreSQL aislado, copiar `.env.example` a `.env`, configurar secretos localmente y ejecutar los comandos que documente el propio proyecto. No apuntar las pruebas al PostgreSQL de Odoo.

## Desarrollo (fase 1: fundamentos e ingesta)

Requisitos locales verificados: Python 3.13 gestionado con uv, Node 24 (npm), Docker para el PostgreSQL desechable.

~~~sh
# Base de datos desechable (loopback 127.0.0.1:5432; nunca producción)
docker compose -f compose.dev.yaml up -d

# Backend (desde backend/)
uv run alembic upgrade head                 # migración 0001 (reversible)
uv run python -m app.cli create-admin --username juanlu
uv run python -m app.cli sync-entities       # catálogo desde config/entities.example.json
uv run pytest                                # pruebas unitarias + integración (BD de pruebas aislada)
uv run ruff check . && uv run ruff format --check .
uv run uvicorn app.main:app --port 8901      # API local (health, auth, sources, energy, climate)

# Analítica diaria (fase 2): worker a las 00:30 Europe/Madrid o manual
uv run python -m app.cli consolidate --date 2026-12-30

# Movilidad (fase 3): paradas/visitas ~03:30 y purga GPS ~04:30 en el worker
uv run python -m app.cli detect-stops --date 2026-12-31
uv run python -m app.cli purge-location

# Meteorología (fase 4): reanálisis Open-Meteo ~05:30; AEMET requiere clave/estación
uv run python -m app.cli sync-weather

# Informes (fase 6): generación diaria ~06:00 y semanal lunes ~06:00 en el worker
uv run python -m app.cli generate-report --type daily --date 2026-12-31
uv run python -m app.cli generate-report --type weekly --date 2026-12-28

# Frontend (desde frontend/)
npm run lint && npm run typecheck && npm run test && npm run build
npm run dev                                   # dev server en puerto 3000
npm run preview                               # panel compilado en puerto 3000

# E2E (fase 5): requiere docker compose -f compose.dev.yaml up -d
# Usa la BD de pruebas aislada; siembra datos sintéticos y levanta backend+panel
npx playwright test

# Panel local con tus datos reales (BD de captura)
uv run --directory backend uvicorn app.main:app --port 8901   # API
npm run preview                                               # panel en :3000
~~~

Notas:
- Las pruebas de integración usan su propia base (`personal_analytics_test`, creada automáticamente): nunca tocan la BD de captura del worker.
- El conector de HA se prueba contra un mock sintético; con `HA_URL`/`HA_TOKEN` vacíos el worker arranca en modo pasivo y no hace llamadas externas.
- La sección `personal` (GPS/zonas) está excluida del allowlist de ingesta; Kiosk está desactivado por defecto (`HA_KIOSK_ENABLED=false`).
- Sin autorización explícita no se contacta HA real ni se ejecuta nada en el VPS.

## Despliegue en el VPS (fase 7)

~~~sh
# En el VPS, clonar y desplegar (solo PAH, nunca Odoo):
cd /opt/stacks
git clone https://github.com/juanluep/personal-analytics-hub.git
cd personal-analytics-hub
cp .env.production.example .env
# Editar .env con los secretos reales (chmod 600 .env)
./scripts/deploy.sh

# Backup inicial (con cron diario a las 05:15):
./scripts/backup.sh
crontab -e  # añadir: 15 5 * * * /opt/stacks/personal-analytics-hub/scripts/backup.sh

# Prueba de restauración (T26):
./scripts/restore-test.sh

# Rollback si algo falla:
./scripts/rollback.sh                # solo detener/levantar
RESTORE_DB=true ./scripts/rollback.sh # detener + restaurar BD del último backup

# Uptime Kuma: monitor HTTP a https://pah.juanlu.org/health/live (cada 60 s)
~~~

**Requisitos previos en el VPS:**
- Red `pah_backend` creada y conectada a `postgres18`
- Red `proxy` (Traefik) accesible desde `pah-web`
- Docker y Compose instalados (verificado: 29.10.1 / v5.8.1)
- `pah.juanlu.org` apuntando al VPS con registro DNS A
- Opcional: `age` para backups cifrados + `rclone` para envío externo

## Documentación
| Documento | Contenido |
|---|---|
| [AGENTS.md](AGENTS.md) | Reglas permanentes de desarrollo |
| [Estado](docs/status.md) | Qué está probado y qué falta |
| [Funcional](docs/functional.md) | Requisitos y criterios de aceptación |
| [Arquitectura](docs/architecture.md) | Servicios, adquisición y procesamiento |
| [Datos](docs/database.md) | Modelo de datos y migraciones |
| [API](docs/api.md) | Contrato REST propuesto |
| [Home Assistant](docs/home-assistant.md) | Inventario, conectividad y calidad |
| [Energía](docs/energy.md) | Cálculos, fuentes y contingencias |
| [Climatización](docs/climatization.md) | Estados, tiempo y consumo |
| [Actividad personal](docs/personal-activity.md) | Oficina, teletrabajo, Pilates |
| [OSM](docs/openstreetmap.md) | Visitas, correcciones y contribuciones |
| [Meteorología](docs/weather.md) | Open-Meteo y observaciones AEMET |
| [Dashboard](docs/dashboard.md) | UI, PWA e informes |
| [Seguridad](docs/security.md) | Privacidad, credenciales y aislamiento |
| [Despliegue](docs/deployment.md) | VPS, Docker y operación |
| [Pruebas](docs/testing.md) | Casos y validación |
| [Roadmap](docs/roadmap.md) | Fases ejecutables |
| [Inicio OpenCode](docs/opencode-start.md) | Prompt de arranque |
| [Referencias](docs/references.md) | Documentación de proveedores |

El archivo `config/entities.example.json` contiene un mapa de entidades reales sin credenciales ni coordenadas personales. Los identificadores y la topología privada se tratan como información personal; mantener el repositorio privado.
