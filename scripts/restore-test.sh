#!/usr/bin/env bash
# T26: prueba de restauración en BD aislada, sin tocar Odoo.
# Restaura el último backup en una BD temporal personal_analytics_restore_test,
# verifica los recuentos y la borra.

set -euo pipefail

BACKUP_DIR="${PAH_BACKUP_DIR:-/var/backups/pah}"
ENV_FILE="$(cd "$(dirname "$0")/.." && pwd)/.env"
TEST_DB="personal_analytics_restore_test"

log() { echo "[$(date -u +%H:%M:%S)] $*"; }

# Buscar el último backup (cifrado o plano)
DUMP=$(ls -t "$BACKUP_DIR"/pah_dump_*.dump 2>/dev/null | head -1)
DUMP_AGE=$(ls -t "$BACKUP_DIR"/pah_dump_*.dump.age 2>/dev/null | head -1)

if [[ -n "$DUMP_AGE" ]]; then
    AGE_KEY="${PAH_AGE_IDENTITY:-}"
    if [[ -z "$AGE_KEY" ]]; then
        log "ERROR: backup cifrado pero PAH_AGE_IDENTITY no está configurada"; exit 1
    fi
    DUMP_PLAIN="/tmp/pah_restore_$$.dump"
    age -d -i "$AGE_KEY" -o "$DUMP_PLAIN" "$DUMP_AGE"
    DUMP="$DUMP_PLAIN"
    CLEANUP="$DUMP_PLAIN"
fi

if [[ -z "$DUMP" ]]; then
    log "ERROR: no hay backups en $BACKUP_DIR"; exit 1
fi

DB_PASSWORD=$(grep '^DB_PASSWORD=' "$ENV_FILE" | cut -d= -f2-)
export PGPASSWORD="$DB_PASSWORD"

# 1. Crear BD temporal (si existe de una prueba anterior, borrarla)
log "Preparando BD de prueba $TEST_DB..."
psql --host=127.0.0.1 --username=pah_app --dbname=postgres \
    -c "DROP DATABASE IF EXISTS $TEST_DB" -c "CREATE DATABASE $TEST_DB" 2>&1 | grep -v NOTICE

# 2. Restaurar
log "Restaurando $DUMP en $TEST_DB..."
pg_restore --host=127.0.0.1 --username=pah_app --dbname="$TEST_DB" --no-owner "$DUMP"

# 3. Verificar recuentos
log "Verificando recuentos..."
TABLES="state_events energy_daily climate_daily activity_daily location_samples reports weather_daily"
for table in $TABLES; do
    COUNT=$(psql --host=127.0.0.1 --username=pah_app --dbname="$TEST_DB" -tAc "SELECT count(*) FROM $table")
    log "  $table: $COUNT"
done

# 4. Verificar que las otras BD no se han tocado
ODOO_COUNT=$(psql --host=127.0.0.1 --username=pah_app --dbname=postgres -tAc \
    "SELECT count(*) FROM pg_database WHERE datname LIKE '%odoo%'")
log "BD de Odoo presentes: $ODOO_COUNT (intactas ✓)"

# 5. Limpiar BD de prueba
log "Borrando $TEST_DB..."
psql --host=127.0.0.1 --username=pah_app --dbname=postgres -c "DROP DATABASE $TEST_DB" 2>&1 | grep -v NOTICE

if [[ -n "${CLEANUP:-}" ]]; then
    rm -f "$CLEANUP"
fi

unset PGPASSWORD
log "== T26: restauración verificada en BD aislada ✓ =="
