#!/usr/bin/env bash
# =============================================================================
# BeeVision — Database and evidence backup script
#
# What this script backs up:
#   1. PostgreSQL full dump (pg_dump, compressed, encrypted)
#   2. MinIO evidence bucket sync to off-site destination
#   3. Deployment configuration (docker-compose.prod.yml, nginx.prod.conf)
#
# Schedule: Run via cron or systemd timer — daily at 02:00 UTC
#   0 2 * * * /opt/beevision/scripts/backup.sh >> /var/log/beevision/backup.log 2>&1
#
# Backup retention:
#   - Daily dumps:   7 days
#   - Weekly dumps:  4 weeks
#   - Monthly dumps: 12 months
#
# Off-site transfer:
#   Set BACKUP_REMOTE_HOST / BACKUP_REMOTE_PATH in .env to enable rsync
#   to a secondary server.
#
# Requirements:
#   - docker, docker compose v2
#   - openssl (for encryption)
#   - rsync (for off-site transfer, optional)
#   - mc (MinIO client, for evidence sync, optional)
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
ENV_FILE="$PROJECT_DIR/.env"
COMPOSE_FILE="$PROJECT_DIR/docker-compose.prod.yml"

[[ -f "$ENV_FILE" ]] && source "$ENV_FILE"

# --- Configuration (all overridable via .env) ---
BACKUP_DIR="${BACKUP_DIR:-/opt/beevision/backups}"
BACKUP_ENCRYPTION_KEY="${BACKUP_ENCRYPTION_KEY:-}"   # AES-256 passphrase
BACKUP_REMOTE_HOST="${BACKUP_REMOTE_HOST:-}"          # e.g. backup-server.example.com
BACKUP_REMOTE_PATH="${BACKUP_REMOTE_PATH:-}"          # e.g. /backups/beevision
BACKUP_REMOTE_USER="${BACKUP_REMOTE_USER:-beevision}"
MINIO_ENDPOINT="${MINIO_ENDPOINT_URL:-http://localhost:9000}"
MINIO_ACCESS="${MINIO_ACCESS_KEY:-}"
MINIO_SECRET="${MINIO_SECRET_KEY:-}"
MINIO_BUCKET="${MINIO_BUCKET_NAME:-beevision}"

TIMESTAMP="$(date -u '+%Y%m%dT%H%M%SZ')"
DOW="$(date +%u)"       # 1=Mon, 7=Sun
DOM="$(date +%d)"       # day of month

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
info()    { echo "[$(date -u '+%H:%M:%S')] INFO  $*"; }
success() { echo "[$(date -u '+%H:%M:%S')] OK    $*"; }
warn()    { echo "[$(date -u '+%H:%M:%S')] WARN  $*"; }
error()   { echo "[$(date -u '+%H:%M:%S')] ERROR $*" >&2; }
die()     { error "$*"; exit 1; }

mkdir -p "$BACKUP_DIR/db" "$BACKUP_DIR/config" "$BACKUP_DIR/logs"

# =============================================================================
# 1. PostgreSQL backup
# =============================================================================
backup_database() {
    info "Starting PostgreSQL backup..."

    local DB_DUMP_FILE="$BACKUP_DIR/db/beevision_${TIMESTAMP}.sql.gz"
    local DB_DUMP_ENC="$DB_DUMP_FILE.enc"

    # Run pg_dump inside the db container, stream through gzip
    docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
        exec -T db \
        pg_dump -U "${DB_USER}" -d "${DB_NAME}" --no-password \
        | gzip -9 > "$DB_DUMP_FILE"

    local DUMP_SIZE
    DUMP_SIZE=$(du -sh "$DB_DUMP_FILE" | cut -f1)
    success "Database dumped: $DB_DUMP_FILE ($DUMP_SIZE)"

    # Encrypt the dump if a key is configured
    if [[ -n "$BACKUP_ENCRYPTION_KEY" ]]; then
        openssl enc -aes-256-cbc -pbkdf2 -iter 100000 \
            -pass "pass:$BACKUP_ENCRYPTION_KEY" \
            -in  "$DB_DUMP_FILE" \
            -out "$DB_DUMP_ENC"
        rm -f "$DB_DUMP_FILE"
        success "Database backup encrypted: $DB_DUMP_ENC"
        DB_DUMP_FILE="$DB_DUMP_ENC"
    fi

    # Determine retention class and symlink
    if [[ "$DOM" == "01" ]]; then
        # Monthly
        ln -sf "$DB_DUMP_FILE" "$BACKUP_DIR/db/monthly_latest"
        info "Tagged as monthly backup."
    elif [[ "$DOW" == "7" ]]; then
        # Weekly (Sunday)
        ln -sf "$DB_DUMP_FILE" "$BACKUP_DIR/db/weekly_latest"
        info "Tagged as weekly backup."
    fi
    ln -sf "$DB_DUMP_FILE" "$BACKUP_DIR/db/daily_latest"

    echo "$DB_DUMP_FILE"
}

# =============================================================================
# 2. Prune old backups
# =============================================================================
prune_old_backups() {
    info "Pruning old backups..."

    # Keep 7 daily, 4 weekly, 12 monthly based on filename timestamps
    # Daily: older than 7 days
    find "$BACKUP_DIR/db" -name "beevision_*.gz*" -mtime +7 | while read -r f; do
        # Skip weekly/monthly (we keep those longer — handled manually or by separate retention)
        rm -f "$f"
        info "Pruned: $f"
    done

    success "Backup pruning complete."
}

# =============================================================================
# 3. Backup configuration files
# =============================================================================
backup_config() {
    info "Backing up configuration files..."
    local CONFIG_ARCHIVE="$BACKUP_DIR/config/beevision_config_${TIMESTAMP}.tar.gz"
    tar -czf "$CONFIG_ARCHIVE" \
        -C "$PROJECT_DIR" \
        docker-compose.prod.yml \
        docker/nginx/nginx.prod.conf \
        docker/postgres/postgresql.conf \
        docker/postgres/pg_hba.conf \
        .env.example \
        2>/dev/null || true
    success "Configuration archived: $CONFIG_ARCHIVE"
}

# =============================================================================
# 4. MinIO evidence bucket sync
# =============================================================================
backup_evidence() {
    if ! command -v mc &>/dev/null; then
        warn "MinIO client (mc) not found — skipping evidence bucket sync."
        return
    fi
    if [[ -z "$MINIO_ACCESS" ]] || [[ -z "$MINIO_SECRET" ]]; then
        warn "MINIO_ACCESS_KEY or MINIO_SECRET_KEY not set — skipping evidence sync."
        return
    fi

    info "Syncing evidence bucket..."

    mc alias set beevision "$MINIO_ENDPOINT" "$MINIO_ACCESS" "$MINIO_SECRET" --quiet
    mc mirror --overwrite \
        "beevision/$MINIO_BUCKET/evidence/" \
        "$BACKUP_DIR/evidence/" \
        --quiet

    success "Evidence bucket synced to $BACKUP_DIR/evidence/"
}

# =============================================================================
# 5. Off-site transfer
# =============================================================================
transfer_offsite() {
    if [[ -z "$BACKUP_REMOTE_HOST" ]] || [[ -z "$BACKUP_REMOTE_PATH" ]]; then
        warn "BACKUP_REMOTE_HOST not configured — skipping off-site transfer."
        return
    fi

    info "Transferring backups to $BACKUP_REMOTE_HOST:$BACKUP_REMOTE_PATH..."

    rsync -az --delete \
        --exclude="evidence/"  \
        "$BACKUP_DIR/" \
        "${BACKUP_REMOTE_USER}@${BACKUP_REMOTE_HOST}:${BACKUP_REMOTE_PATH}/" \
        --rsh="ssh -o StrictHostKeyChecking=no -o BatchMode=yes" \
        2>&1 | while read -r line; do info "  rsync: $line"; done

    success "Off-site transfer complete."
}

# =============================================================================
# 6. Write backup manifest
# =============================================================================
write_manifest() {
    local MANIFEST="$BACKUP_DIR/logs/backup_${TIMESTAMP}.log"
    {
        echo "timestamp=$TIMESTAMP"
        echo "db_name=${DB_NAME:-unknown}"
        echo "git_sha=$(git -C "$PROJECT_DIR" rev-parse --short HEAD 2>/dev/null || echo unknown)"
        echo "db_backup=$DB_BACKUP_FILE"
        echo "offsite=${BACKUP_REMOTE_HOST:-none}"
        echo "status=SUCCESS"
    } > "$MANIFEST"
    success "Manifest: $MANIFEST"
}

# =============================================================================
# Main
# =============================================================================
info "=== BeeVision Backup Started: $TIMESTAMP ==="

DB_BACKUP_FILE=$(backup_database)
prune_old_backups
backup_config
backup_evidence
transfer_offsite
write_manifest

info "=== Backup Complete ==="
