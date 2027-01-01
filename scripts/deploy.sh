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
docker network inspect pah_backend --format '{{.Name}}' 2>/dev/null || {
    log "ERROR: la red pah_backend no existe"; exit 1
}
docker network inspect proxy --format '{{.Name}}' 2>/dev/null || {
    log "ERROR: la red proxy no existe"; exit 1
}

# 3. Construir imágenes PRIMERO (para poder usar la imagen del API en la migración)
log "Construyendo imágenes..."
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" build --no-cache

# 4. Migración de BD usando la imagen del API (todas las dependencias incluidas)
log "Aplicando migraciones..."
DB_PASSWORD=$(grep '^DB_PASSWORD=' "$ENV_FILE" | cut -d= -f2-)
API_IMAGE=$(docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" images -q pah-api 2>/dev/null || \
    docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" config --format '{{.Name}}' 2>/dev/null || echo "")
# Usar el nombre de imagen generado por compose
API_IMAGE_NAME=$(docker images --format '{{.Repository}}:{{.Tag}}' | grep 'pah-api' | head -1)
if [[ -z "$API_IMAGE_NAME" ]]; then
    log "ERROR: no se pudo identificar la imagen de pah-api"; exit 1
fi
log "Usando imagen: $API_IMAGE_NAME"

docker run --rm \
    --network pah_backend \
    -v "$STACK_DIR/backend:/app/code" \
    -v "$STACK_DIR/config:/app/config:ro" \
    -e PYTHONPATH=/app/code \
    -e PAH_DATABASE_URL="postgresql+psycopg://pah_app:${DB_PASSWORD}@postgres18:5432/personal_analytics" \
    "$API_IMAGE_NAME" \
    sh -c "cd /app/code && alembic upgrade head" 2>&1 | tail -5

# 5. Validar compose
log "Validando compose..."
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" config --quiet

# 6. Levantar SOLO el stack de PAH
log "Levantando PAH..."
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" up -d

# 7. Esperar health
log "Esperando health del API..."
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

# 9. Verificar TLS
DOMAIN=$(grep '^PAH_DOMAIN=' "$ENV_FILE" | cut -d= -f2- || echo 'pah.juanlu.org')
log "Verificando https://$DOMAIN/health/live ..."
curl -s -o /dev/null -w "HTTPS %{http_code}" "https://$DOMAIN/health/live" 2>/dev/null || \
    log "AVISO: TLS no disponible todavía (Traefik puede tardar en emitir el certificado)"

# 10. Backup inicial
log "Realizando backup inicial..."
if [[ -x "$STACK_DIR/scripts/backup.sh" ]]; then
    "$STACK_DIR/scripts/backup.sh" || log "AVISO: backup inicial falló (revisar manualmente)"
fi

log "== Despliegue completado =="
log "Revisa: docker compose -f $COMPOSE_FILE logs -f"
log "Uptime Kuma: configura un monitor HTTP a https://$DOMAIN/health/live"
