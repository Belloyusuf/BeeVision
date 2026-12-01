#!/usr/bin/env bash
# =============================================================================
# BeeVision — Deployment status checker
# Shows current service states, recent logs, and deployment history.
# Usage: ./scripts/check_deployment.sh
# =============================================================================

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="$PROJECT_DIR/docker-compose.prod.yml"
ENV_FILE="$PROJECT_DIR/.env"
DEPLOY_LOG="$PROJECT_DIR/logs/deployments.log"

CYAN='\033[0;36m'; GREEN='\033[0;32m'; RED='\033[0;31m'; NC='\033[0m'

echo -e "${CYAN}=== BeeVision Deployment Status ===${NC}"
echo "Time: $(date -u '+%Y-%m-%dT%H:%M:%SZ')"
echo ""

# Current image tag
CURRENT_TAG=$(cat "$PROJECT_DIR/.current_deployed_tag" 2>/dev/null || echo "unknown")
echo -e "Current tag: ${GREEN}$CURRENT_TAG${NC}"

# Git state
GIT_SHA=$(git -C "$PROJECT_DIR" rev-parse --short HEAD 2>/dev/null || echo "unknown")
GIT_BRANCH=$(git -C "$PROJECT_DIR" branch --show-current 2>/dev/null || echo "unknown")
echo "Git: $GIT_BRANCH @ $GIT_SHA"
echo ""

# Service health
echo -e "${CYAN}--- Service Status ---${NC}"
docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" ps 2>/dev/null || echo "Docker Compose unavailable"

# Recent deployment log
echo ""
echo -e "${CYAN}--- Recent Deployments ---${NC}"
if [[ -f "$DEPLOY_LOG" ]]; then
    tail -10 "$DEPLOY_LOG"
else
    echo "No deployment log found."
fi
