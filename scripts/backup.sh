#!/usr/bin/env bash
# Backup cifrado de la BD PAH (docs/deployment.md).
# pg_dump personal_analytics, formato custom, comprimido y cifrado con age.
# Excluye coordenadas crudas conforme a la política de retención (T24).
#
# CRONTab sugerida: 15 5 * * * /opt/stacks/personal-analytics-hub/scripts/backup.sh

set -euo pipefail

STACK_DIR="$(cd "$(dirname "$0")/.." && pwd)"
BACKUP_DIR="${PAH_BACKUP_DIR:-/var/backups/pah}"
ENV_FILE="$STACK_DIR/.env"
TIMESTAMP=$(date -u +%Y%m%dT%H%M)
RETENTION_DAYS=30

log() { echo "[$(date -u +%H:%M:%S)] $*"; }

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"

DB_PASSWORD=$(grep '^DB_PASSWORD=' "$ENV_FILE" | cut -d= -f2-)
export PGPASSWORD="$DB_PASSWORD"

# 1. Purga de coordenadas vencidas ANTES del backup (menos datos sensibles)
log "Purgando coordenadas vencidas..."
docker exec pah_postgres_dev psql -U pah_app -d personal_analytics -tAc "
    DELETE FROM location_samples WHERE observed_at < now() - interval '7 days';
    UPDATE detected_stops SET center_latitude = NULL, center_longitude = NULL, accuracy_m = NULL
    WHERE ended_at < now() - interval '7 days' AND center_latitude IS NOT NULL
    AND NOT EXISTS (SELECT 1 FROM visits v WHERE v.stop_id = detected_stops.id AND v.status = 'confirmed');
" 2>/dev/null || log "AVISO: purga pre-backup falló (continuando)"

# 2. pg_dump formato custom (no toca Odoo)
DUMP_FILE="$BACKUP_DIR/pah_dump_$TIMESTAMP.dump"
log "Dump: $DUMP_FILE"
pg_dump \
    --host=127.0.0.1 --port=5432 \
    --username=pah_app --dbname=personal_analytics \
    --format=custom --compress=9 \
    --file="$DUMP_FILE"

# 3. Cifrar con age (si hay clave pública)
AGE_KEY="${PAH_AGE_RECIPIENT:-}"
if [[ -n "$AGE_KEY" ]] && command -v age >/dev/null 2>&1; then
    ENCRYPTED="$DUMP_FILE.age"
    age -r "$AGE_KEY" -o "$ENCRYPTED" "$DUMP_FILE"
    rm "$DUMP_FILE"
    log "Backup cifrado: $ENCRYPTED"
else
    chmod 600 "$DUMP_FILE"
    log "Backup sin cifrar (instala age y configura PAH_AGE_RECIPIENT)"
fi

# 4. Rotación
find "$BACKUP_DIR" -name 'pah_dump_*.dump*' -mtime +$RETENTION_DAYS -delete
log "Backups conservados: $(ls "$BACKUP_DIR" | wc -l)"

# 5. Enviar a almacenamiento externo (opcional, requiere configuración)
if [[ -n "${PAH_BACKUP_REMOTE:-}" ]]; then
    log "Enviando a almacenamiento externo..."
    rclone copy "$BACKUP_DIR" "$PAH_BACKUP_REMOTE" --min-age 1m 2>/dev/null || \
        log "AVISO: rclone no configurado o fallo de envío"
fi

unset PGPASSWORD
log "Backup completado"
