#!/usr/bin/env bash
# =============================================================================
# BeeVision — Backup verification script
#
# Verifies a backup file without restoring it to production:
#   1. Checks gzip integrity
#   2. Decrypts (if encrypted) to a temp location
#   3. Spins up a temporary PostgreSQL container
#   4. Restores into the temp database
#   5. Runs basic SQL sanity checks (table counts)
#   6. Tears down the temp container
#
# Run monthly in staging to confirm backups are actually restorable.
#
# Usage:
#   ./scripts/verify_backup.sh --backup <path> [--env-file <path>]
# =============================================================================

set -euo pipefail

BACKUP_FILE=""
ENV_FILE="$(dirname "$0")/../.env"
TEMP_CONTAINER="beevision_backup_verify_$$"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --backup)   BACKUP_FILE="$2"; shift ;;
        --env-file) ENV_FILE="$2";    shift ;;
        *) echo "Unknown: $1"; exit 1 ;;
    esac
    shift
done

[[ -f "$ENV_FILE" ]] && source "$ENV_FILE"
[[ -n "$BACKUP_FILE" ]] || { echo "Usage: $0 --backup <file>"; exit 1; }
[[ -f "$BACKUP_FILE" ]] || { echo "Backup not found: $BACKUP_FILE"; exit 1; }

BACKUP_ENCRYPTION_KEY="${BACKUP_ENCRYPTION_KEY:-}"
TEMP_DIR=$(mktemp -d)
RESTORE_FILE="$BACKUP_FILE"

cleanup() {
    docker rm -f "$TEMP_CONTAINER" 2>/dev/null || true
    rm -rf "$TEMP_DIR"
}
trap cleanup EXIT

echo "=== BeeVision Backup Verification ==="
echo "File: $BACKUP_FILE"
echo "Time: $(date -u '+%Y-%m-%dT%H:%M:%SZ')"
echo ""

# Step 1: Integrity check
echo "[1/4] Checking file integrity..."
if [[ "$BACKUP_FILE" == *.enc ]]; then
    [[ -n "$BACKUP_ENCRYPTION_KEY" ]] || { echo "FAIL: Need BACKUP_ENCRYPTION_KEY to verify encrypted backup."; exit 1; }
    RESTORE_FILE="$TEMP_DIR/backup_verify.sql.gz"
    openssl enc -d -aes-256-cbc -pbkdf2 -iter 100000 \
        -pass "pass:$BACKUP_ENCRYPTION_KEY" \
        -in "$BACKUP_FILE" -out "$RESTORE_FILE"
    echo "  Decrypted OK."
fi

if [[ "$RESTORE_FILE" == *.gz ]]; then
    gzip -t "$RESTORE_FILE" && echo "  Gzip integrity: OK" || { echo "  FAIL: Corrupt gzip"; exit 1; }
fi

# Step 2: Spin up temporary PostgreSQL
echo "[2/4] Starting temporary PostgreSQL container..."
docker run -d --name "$TEMP_CONTAINER" \
    -e POSTGRES_PASSWORD=verify_temp \
    -e POSTGRES_DB=verify_db \
    -e POSTGRES_USER=verify_user \
    postgis/postgis:15-3.3 >/dev/null

# Wait for postgres to be ready
for i in $(seq 1 30); do
    docker exec "$TEMP_CONTAINER" pg_isready -U verify_user -d verify_db -q && break
    sleep 1
done
echo "  Container ready."

# Step 3: Restore
echo "[3/4] Restoring backup into temporary database..."
if [[ "$RESTORE_FILE" == *.gz ]]; then
    gunzip -c "$RESTORE_FILE" | \
        docker exec -i "$TEMP_CONTAINER" psql -U verify_user -d verify_db -q
else
    docker exec -i "$TEMP_CONTAINER" psql -U verify_user -d verify_db -q < "$RESTORE_FILE"
fi
echo "  Restore complete."

# Step 4: Sanity checks
echo "[4/4] Running sanity checks..."
TABLES=$(docker exec "$TEMP_CONTAINER" psql -U verify_user -d verify_db -t \
    -c "SELECT count(*) FROM information_schema.tables WHERE table_schema='public';" 2>/dev/null | tr -d ' ')

USERS=$(docker exec "$TEMP_CONTAINER" psql -U verify_user -d verify_db -t \
    -c "SELECT count(*) FROM accounts_user;" 2>/dev/null | tr -d ' ' || echo "0")

echo "  Tables in public schema: $TABLES"
echo "  User records: $USERS"

if [[ "$TABLES" -gt 10 ]]; then
    echo ""
    echo "✓ BACKUP VERIFICATION PASSED"
    echo "  Tables: $TABLES  |  Users: $USERS"
    exit 0
else
    echo ""
    echo "✗ BACKUP VERIFICATION FAILED — too few tables ($TABLES)"
    exit 1
fi
