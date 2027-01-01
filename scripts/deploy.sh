#!/usr/bin/env bash
# Despliegue de PAH en el VPS (docs/deployment.md).
# Ejecutar desde /opt/stacks/personal-analytics-hub
# NO toca el stack de Odoo en ningún momento.

set -euo pipefail

STACK_DIR="$(cd "$(dirname "$0")/.." && pwd)"
COMPOSE_FILE="$STACK_DIR/compose.yaml"
ENV_FILE="$STACK_DIR/.env"

log() { echo "[$(date -u +%H:%M:%S)] $*"; }

log "== Despliegue PAH =="

# 1. Verificar .env
if [[ ! -f "$ENV_FILE" ]]; then
    log "ERROR: falta .env en $STACK_DIR"; exit 1
fi
chmod 600 "$ENV_FILE"

# 2. Verificar redes
log "Verificando redes..."
docker network inspect pah_backend --format '{{.Name}} {{.Created}}' 2>/dev/null || {
    log "ERROR: la red pah_backend no existe"; exit 1
}
docker network inspect proxy --format '{{.Name}}' 2>/dev/null || {
    log "ERROR: la red proxy no existe"; exit 1
}

# 3. Migración de BD (sin tocar Odoo) — dentro de Docker, no en el host
log "Aplicando migraciones..."
DB_PASSWORD=$(grep '^DB_PASSWORD=' "$ENV_FILE" | cut -d= -f2-)
docker run --rm \
    --network pah_backend \
    -v "$STACK_DIR/backend:/app" \
    -w /app \
    -e PYTHONPATH=/app \
    -e PAH_DATABASE_URL="postgresql+psycopg://pah_app:${DB_PASSWORD}@postgres18:5432/personal_analytics" \
    python:3.13-slim \
    sh -c "pip install --no-cache-dir -q psycopg[binary] sqlalchemy alembic && alembic upgrade head" 2>&1 | grep -v '^\(INFO\|Requirement\|Collecting\|Downloading\|Installing\)' || true

# 4. Validar compose sin imprimir secretos
log "Validando compose..."
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" config --quiet

# 5. Construir imágenes
log "Construyendo imágenes..."
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" build --no-cache

# 6. Levantar SOLO el stack de PAH (nunca el de Odoo)
log "Levantando PAH..."
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" up -d

# 7. Esperar health
log "Esperando health..."
for i in $(seq 1 30); do
    if curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:8901/health/live" 2>/dev/null | grep -q 200; then
        log "API healthy ✓"; break
    fi
    sleep 2
    if [[ $i -eq 30 ]]; then
        log "ADVERTENCIA: API no responde tras 60s. Revisar: docker logs pah-api"
    fi
done

# 8. Verificar contenedores
log "Contenedores activos:"
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" ps --format 'table {{.Name}}\t{{.Status}}'

# 9. Verificar TLS (dominio desde Traefik)
DOMAIN=$(grep '^PAH_DOMAIN=' "$ENV_FILE" | cut -d= -f2- || echo 'pah.juanlu.org')
log "Verificando https://$DOMAIN/health/live ..."
curl -s -o /dev/null -w "HTTPS %{http_code}" "https://$DOMAIN/health/live" || \
    log "ADVERTENCIA: TLS no disponible todavía (Traefik puede tardar en emitir el certificado)"

# 10. Backup inicial
log "Realizando backup inicial..."
"$STACK_DIR/scripts/backup.sh"

log "== Despliegue completado =="
log "Revisa: docker compose -f $COMPOSE_FILE logs -f"
log "Uptime Kuma: configura un monitor HTTP a https://$DOMAIN/health/live"
