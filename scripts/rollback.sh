#!/usr/bin/env bash
# Rollback de PAH: detener, volver a la imagen anterior y restaurar BD si es
# necesario. NUNCA toca el stack de Odoo (docs/deployment.md, paso 6).

set -euo pipefail

STACK_DIR="$(cd "$(dirname "$0")/.." && pwd)"
COMPOSE_FILE="$STACK_DIR/compose.yaml"
ENV_FILE="$STACK_DIR/.env"
BACKUP_DIR="${PAH_BACKUP_DIR:-/var/backups/pah}"
TARGET_REVISION="${1:-}"

log() { echo "[$(date -u +%H:%M:%S)] $*"; }

log "== Rollback PAH =="

# 1. Detener PAH (solo PAH, nunca Odoo)
log "Deteniendo PAH..."
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" down

# 2. Si se especifica revisión git, volver a ella
if [[ -n "$TARGET_REVISION" ]]; then
    log "Volviendo a $TARGET_REVISION..."
    git checkout "$TARGET_REVISION"
    log "Reconstruyendo imágenes..."
    docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" build --no-cache
fi

# 3. Si hay backup y se pide restauración de BD
if [[ "${RESTORE_DB:-}" == "true" ]]; then
    DUMP=$(ls -t "$BACKUP_DIR"/pah_dump_*.dump 2>/dev/null | head -1)
    DUMP_AGE=$(ls -t "$BACKUP_DIR"/pah_dump_*.dump.age 2>/dev/null | head -1)
    if [[ -n "$DUMP_AGE" ]]; then
        log "ADVERTENCIA: backup cifrado; usa restore-test.sh manualmente"
    elif [[ -n "$DUMP" ]]; then
        DB_PASSWORD=$(grep '^DB_PASSWORD=' "$ENV_FILE" | cut -d= -f2-)
        export PGPASSWORD="$DB_PASSWORD"
        log "Restaurando $DUMP en personal_analytics..."
        # Borrar y recrear SOLO la BD de PAH
        psql --host=127.0.0.1 --username=pah_app --dbname=postgres \
            -c "DROP DATABASE personal_analytics" \
            -c "CREATE DATABASE personal_analytics" 2>&1 | grep -v NOTICE
        pg_restore --host=127.0.0.1 --username=pah_app --dbname=personal_analytics --no-owner "$DUMP"
        unset PGPASSWORD
        log "BD restaurada"
    else
        log "Sin backups encontrados; BD no restaurada"
    fi
fi

# 4. Reaplicar migraciones (por si la revisión anterior tenía un esquema distinto)
log "Reaplicando migraciones..."
cd "$STACK_DIR/backend"
uv run alembic downgrade base && uv run alembic upgrade head 2>/dev/null || \
    log "AVISO: migraciones no se pudieron reaplicar (revisar manualmente)"
cd "$STACK_DIR"

# 5. Levantar de nuevo
log "Levantando PAH..."
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" up -d

log "== Rollback completado =="
log "Verifica: docker compose -f $COMPOSE_FILE logs -f"
