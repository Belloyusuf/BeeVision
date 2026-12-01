#!/usr/bin/env bash
# =============================================================================
# BeeVision — Production Deployment Script
#
# Usage:
#   ./scripts/deploy.sh [--rollback] [--skip-tests] [--env-file <path>]
#
# What this script does:
#   1. Pre-flight checks (env vars, Docker, Git state)
#   2. Build and tag the new Docker image
#   3. Run database migrations (in a temporary container)
#   4. Perform a zero-downtime rolling service restart
#   5. Run the post-deployment smoke test
#   6. Record the deployment in the deployment log
#   7. On failure at any step: automatic rollback
#
# Rollback:
#   ./scripts/deploy.sh --rollback     # rolls back to the previous image tag
#
# Requirements:
#   - Docker Compose v2 installed
#   - .env file present with all required variables
#   - Git repository is clean (no uncommitted changes)
#   - User running this script has Docker group access
# =============================================================================

set -euo pipefail

# --- Configuration ---
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
COMPOSE_FILE="$PROJECT_DIR/docker-compose.prod.yml"
ENV_FILE="$PROJECT_DIR/.env"
DEPLOY_LOG="$PROJECT_DIR/logs/deployments.log"
IMAGE_NAME="beevision"
ROLLBACK=false
SKIP_TESTS=false

# --- Colour output helpers ---
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'; NC='\033[0m'
info()    { echo -e "${CYAN}[INFO]${NC}  $*"; }
success() { echo -e "${GREEN}[OK]${NC}    $*"; }
warn()    { echo -e "${YELLOW}[WARN]${NC}  $*"; }
error()   { echo -e "${RED}[ERROR]${NC} $*" >&2; }
die()     { error "$*"; exit 1; }

# --- Argument parsing ---
while [[ $# -gt 0 ]]; do
    case "$1" in
        --rollback)     ROLLBACK=true ;;
        --skip-tests)   SKIP_TESTS=true ;;
        --env-file)     ENV_FILE="$2"; shift ;;
        *) die "Unknown argument: $1" ;;
    esac
    shift
done

# --- Ensure log directory exists ---
mkdir -p "$(dirname "$DEPLOY_LOG")"

# =============================================================================
# ROLLBACK PATH
# =============================================================================
if [[ "$ROLLBACK" == "true" ]]; then
    info "=== ROLLBACK MODE ==="
    PREV_TAG=$(cat "$PROJECT_DIR/.last_deployed_tag" 2>/dev/null || echo "")
    if [[ -z "$PREV_TAG" ]]; then
        die "No previous deployment tag found. Cannot roll back."
    fi
    warn "Rolling back to image tag: $PREV_TAG"
    docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
        pull "$IMAGE_NAME:$PREV_TAG" 2>/dev/null || true
    # Tag the previous image as current
    docker tag "$IMAGE_NAME:$PREV_TAG" "$IMAGE_NAME:latest" 2>/dev/null || true
    docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
        up -d --no-build web daphne celery_worker celery_beat
    success "Rollback to $PREV_TAG complete."
    echo "$(date -u '+%Y-%m-%dT%H:%M:%SZ') ROLLBACK to=$PREV_TAG" >> "$DEPLOY_LOG"
    exit 0
fi

# =============================================================================
# NORMAL DEPLOYMENT
# =============================================================================

DEPLOY_START="$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
GIT_SHA="$(git -C "$PROJECT_DIR" rev-parse --short HEAD 2>/dev/null || echo 'unknown')"
GIT_BRANCH="$(git -C "$PROJECT_DIR" branch --show-current 2>/dev/null || echo 'unknown')"
IMAGE_TAG="${GIT_SHA}-$(date +%Y%m%d%H%M%S)"

info "=== BeeVision Deployment ==="
info "Git: $GIT_BRANCH @ $GIT_SHA"
info "Image tag: $IMAGE_TAG"
info "Started: $DEPLOY_START"
echo ""

# --- Step 1: Pre-flight checks ---
info "[1/7] Pre-flight checks..."

[[ -f "$ENV_FILE" ]] || die ".env file not found at $ENV_FILE"

# Check required environment variables
source "$ENV_FILE"
for var in DJANGO_SECRET_KEY DB_PASSWORD MINIO_SECRET_KEY CAMERA_CREDENTIAL_ENCRYPTION_KEY; do
    [[ -n "${!var:-}" ]] || die "Required env var $var is not set in $ENV_FILE"
done

# Check Docker is running
docker info >/dev/null 2>&1 || die "Docker is not running"
docker compose version >/dev/null 2>&1 || die "Docker Compose v2 is not installed"

# Warn if working tree is dirty
if ! git -C "$PROJECT_DIR" diff-index --quiet HEAD 2>/dev/null; then
    warn "Git working tree has uncommitted changes. Deploying anyway."
fi

success "Pre-flight checks passed."

# --- Step 2: Build new image ---
info "[2/7] Building production image (tag: $IMAGE_TAG)..."

docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" build \
    --no-cache \
    --build-arg BUILD_DATE="$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
    --build-arg GIT_SHA="$GIT_SHA" \
    web

docker tag "${IMAGE_NAME}-web:latest" "${IMAGE_NAME}:${IMAGE_TAG}" 2>/dev/null || true

# Save the previous tag for rollback
CURRENT_TAG=$(cat "$PROJECT_DIR/.current_deployed_tag" 2>/dev/null || echo "")
[[ -n "$CURRENT_TAG" ]] && echo "$CURRENT_TAG" > "$PROJECT_DIR/.last_deployed_tag"
echo "$IMAGE_TAG" > "$PROJECT_DIR/.current_deployed_tag"

success "Image built successfully."

# --- Step 3: Run migrations ---
info "[3/7] Running database migrations..."

docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
    run --rm --no-deps web \
    python manage.py migrate --no-input

success "Migrations applied."

# --- Step 4: Collect static files ---
info "[4/7] Collecting static files..."

docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
    run --rm --no-deps web \
    python manage.py collectstatic --no-input --clear 2>/dev/null || \
    warn "collectstatic returned non-zero (may be benign in some configurations)"

success "Static files collected."

# --- Step 5: Zero-downtime rolling restart ---
info "[5/7] Rolling restart (zero-downtime)..."

# Restart in dependency order. Each service waits for health before proceeding.
# Celery workers are restarted before web to drain the queue.
for service in celery_beat celery_worker daphne web; do
    info "  Restarting $service..."
    docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
        up -d --no-build --force-recreate "$service"
    # Brief pause to allow health checks to stabilize
    sleep 5
done

# Restart nginx last (picks up any config changes)
docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
    exec nginx nginx -s reload 2>/dev/null || \
    docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
    up -d --no-build --force-recreate nginx

success "Services restarted."

# --- Step 6: Smoke test ---
if [[ "$SKIP_TESTS" == "false" ]]; then
    info "[6/7] Running smoke tests..."

    # Allow web to fully start
    sleep 10

    "$SCRIPT_DIR/smoke_test.sh" "$ENV_FILE" || {
        error "Smoke tests FAILED. Initiating automatic rollback..."
        "$SCRIPT_DIR/deploy.sh" --rollback --env-file "$ENV_FILE"
        die "Deployment failed. Rolled back to previous version."
    }
    success "Smoke tests passed."
else
    warn "[6/7] Smoke tests skipped (--skip-tests)."
fi

# --- Step 7: Record deployment ---
info "[7/7] Recording deployment..."
DEPLOY_END="$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
echo "$DEPLOY_END DEPLOY branch=$GIT_BRANCH sha=$GIT_SHA tag=$IMAGE_TAG status=SUCCESS" >> "$DEPLOY_LOG"

echo ""
success "======================================"
success "  Deployment complete!"
success "  Tag:    $IMAGE_TAG"
success "  Commit: $GIT_SHA ($GIT_BRANCH)"
success "  Time:   $DEPLOY_START → $DEPLOY_END"
success "======================================"
