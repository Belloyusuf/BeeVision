#!/usr/bin/env bash
# =============================================================================
# BeeVision — Database restore script
#
# Usage:
#   ./scripts/restore.sh --backup <path/to/backup.sql.gz[.enc]>
#                        [--env-file <path>]
#                        [--dry-run]
#
# This script:
#   1. Stops the web/worker services (prevents writes during restore)
#   2. Optionally decrypts the backup file
#   3. Drops and recreates the database
#   4. Restores from the dump
#   5. Runs migrations to ensure schema is current
#   6. Restarts all services
#
# CAUTION: This is a DESTRUCTIVE operation. All current data will be
# replaced by the backup. Only run this in an authorised recovery scenario.
#
# Target RTO: < 4 hours for a pilot-scale database.
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
COMPOSE_FILE="$PROJECT_DIR/docker-compose.prod.yml"
ENV_FILE="$PROJECT_DIR/.env"
BACKUP_FILE=""
DRY_RUN=false

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
info()  { echo "[$(date -u '+%H:%M:%S')] INFO  $*"; }
warn()  { echo "[$(date -u '+%H:%M:%S')] WARN  $*"; }
error() { echo "[$(date -u '+%H:%M:%S')] ERROR $*" >&2; }
die()   { error "$*"; exit 1; }

while [[ $# -gt 0 ]]; do
    case "$1" in
        --backup)    BACKUP_FILE="$2"; shift ;;
        --env-file)  ENV_FILE="$2";    shift ;;
        --dry-run)   DRY_RUN=true ;;
        *) die "Unknown argument: $1" ;;
    esac
    shift
done

[[ -f "$ENV_FILE" ]] && source "$ENV_FILE"
[[ -n "$BACKUP_FILE" ]] || die "Usage: $0 --backup <backup-file>"
[[ -f "$BACKUP_FILE" ]] || die "Backup file not found: $BACKUP_FILE"

BACKUP_ENCRYPTION_KEY="${BACKUP_ENCRYPTION_KEY:-}"

# Safety prompt
echo -e "${RED}"
echo "======================================================"
echo "  DESTRUCTIVE OPERATION: DATABASE RESTORE"
echo "======================================================"
echo "  Backup file : $BACKUP_FILE"
echo "  Database    : ${DB_NAME:-beevision}"
echo "  Host        : ${DB_HOST:-db}"
echo ""
echo "  ALL CURRENT DATA WILL BE REPLACED."
echo "  This cannot be undone."
echo -e "${NC}"

if [[ "$DRY_RUN" == "true" ]]; then
    warn "DRY RUN mode — no changes will be made."
else
    read -r -p "Type 'RESTORE' to confirm: " CONFIRM
    [[ "$CONFIRM" == "RESTORE" ]] || die "Restore cancelled."
fi

info "=== BeeVision Database Restore: $(date -u '+%Y-%m-%dT%H:%M:%SZ') ==="

# Step 1: Stop application services
info "[1/6] Stopping application services..."
if [[ "$DRY_RUN" == "false" ]]; then
    docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
        stop web daphne celery_worker celery_beat
fi
info "Services stopped."

# Step 2: Decrypt if needed
RESTORE_FILE="$BACKUP_FILE"
if [[ "$BACKUP_FILE" == *.enc ]]; then
    info "[2/6] Decrypting backup..."
    [[ -n "$BACKUP_ENCRYPTION_KEY" ]] || die "BACKUP_ENCRYPTION_KEY not set — cannot decrypt."
    RESTORE_FILE="${BACKUP_FILE%.enc}"
    if [[ "$DRY_RUN" == "false" ]]; then
        openssl enc -d -aes-256-cbc -pbkdf2 -iter 100000 \
            -pass "pass:$BACKUP_ENCRYPTION_KEY" \
            -in  "$BACKUP_FILE" \
            -out "$RESTORE_FILE"
    fi
    info "Decrypted to: $RESTORE_FILE"
else
    info "[2/6] Backup is not encrypted — skipping decryption."
fi

# Step 3: Verify backup integrity
info "[3/6] Verifying backup file..."
if [[ "$DRY_RUN" == "false" ]]; then
    if [[ "$RESTORE_FILE" == *.gz ]]; then
        gzip -t "$RESTORE_FILE" || die "Backup file is corrupted (gzip integrity check failed)."
    fi
fi
info "Backup integrity OK."

# Step 4: Drop and recreate database
info "[4/6] Recreating database..."
if [[ "$DRY_RUN" == "false" ]]; then
    docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
        exec -T db psql -U postgres -c "
            SELECT pg_terminate_backend(pid)
            FROM pg_stat_activity
            WHERE datname = '${DB_NAME}' AND pid <> pg_backend_pid();
            DROP DATABASE IF EXISTS ${DB_NAME};
            CREATE DATABASE ${DB_NAME} OWNER ${DB_USER};
        " 2>/dev/null || {
        # Fallback if postgres superuser not available
        docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
            exec -T db dropdb --if-exists -U "${DB_USER}" "${DB_NAME}"
        docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
            exec -T db createdb -U "${DB_USER}" "${DB_NAME}"
    }
fi
info "Database recreated."

# Step 5: Restore from dump
info "[5/6] Restoring database from backup..."
if [[ "$DRY_RUN" == "false" ]]; then
    if [[ "$RESTORE_FILE" == *.gz ]]; then
        gunzip -c "$RESTORE_FILE" | \
            docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
            exec -T db psql -U "${DB_USER}" -d "${DB_NAME}"
    else
        docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
            exec -T db psql -U "${DB_USER}" -d "${DB_NAME}" < "$RESTORE_FILE"
    fi
fi
info "Database restored."

# Step 6: Run migrations and restart
info "[6/6] Applying migrations and restarting services..."
if [[ "$DRY_RUN" == "false" ]]; then
    docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
        run --rm --no-deps web python manage.py migrate --no-input

    docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
        up -d web daphne celery_worker celery_beat

    # Clean up decrypted file if we created it
    [[ "$BACKUP_FILE" == *.enc ]] && rm -f "$RESTORE_FILE"
fi

echo ""
info "=== Restore Complete ==="
info "Run ./scripts/smoke_test.sh to verify the restored environment."
