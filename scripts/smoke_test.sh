#!/usr/bin/env bash
# =============================================================================
# BeeVision — Post-deployment smoke test
#
# Checks that the deployed platform is responding correctly.
# Called automatically by deploy.sh. Can also be run manually.
#
# Usage:
#   ./scripts/smoke_test.sh [path/to/.env]
#
# Returns exit code 0 on all tests passing, non-zero on any failure.
# =============================================================================

set -euo pipefail

ENV_FILE="${1:-$(dirname "$0")/../.env}"
[[ -f "$ENV_FILE" ]] && source "$ENV_FILE"

BASE_URL="${BEEVISION_INTERNAL_URL:-http://localhost}"
TIMEOUT=30
PASS=0
FAIL=0

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
pass() { PASS=$((PASS+1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail() { FAIL=$((FAIL+1)); echo -e "  ${RED}✗${NC} $1"; }
info() { echo -e "  ${YELLOW}→${NC} $1"; }

echo ""
echo "BeeVision Smoke Tests — $(date -u '+%Y-%m-%dT%H:%M:%SZ')"
echo "Target: $BASE_URL"
echo "-------------------------------------------"

# Test 1: Health check returns 200
info "Health check endpoint..."
STATUS=$(curl -sf -o /dev/null -w "%{http_code}" \
    --max-time "$TIMEOUT" "$BASE_URL/health/" 2>/dev/null || echo "000")
if [[ "$STATUS" == "200" ]]; then
    pass "GET /health/ → 200"
else
    fail "GET /health/ → $STATUS (expected 200)"
fi

# Test 2: Health check body has status=ok
info "Health check payload..."
BODY=$(curl -sf --max-time "$TIMEOUT" "$BASE_URL/health/" 2>/dev/null || echo "{}")
if echo "$BODY" | grep -q '"status": "ok"'; then
    pass "Health payload: status=ok"
else
    fail "Health payload: status not ok — $BODY"
fi

# Test 3: Login page is reachable (not 500)
info "Login page..."
STATUS=$(curl -sf -o /dev/null -w "%{http_code}" \
    --max-time "$TIMEOUT" "$BASE_URL/accounts/login/" 2>/dev/null || echo "000")
if [[ "$STATUS" == "200" ]]; then
    pass "GET /accounts/login/ → 200"
else
    fail "GET /accounts/login/ → $STATUS"
fi

# Test 4: Static files are served
info "Static file serving..."
STATUS=$(curl -sf -o /dev/null -w "%{http_code}" \
    --max-time "$TIMEOUT" "$BASE_URL/static/css/main.css" 2>/dev/null || echo "000")
if [[ "$STATUS" == "200" || "$STATUS" == "304" ]]; then
    pass "GET /static/css/main.css → $STATUS"
else
    fail "GET /static/css/main.css → $STATUS (expected 200 or 304)"
fi

# Test 5: Metrics endpoint is blocked externally
info "Metrics endpoint blocked externally..."
STATUS=$(curl -sf -o /dev/null -w "%{http_code}" \
    --max-time "$TIMEOUT" "$BASE_URL/metrics" 2>/dev/null || echo "000")
if [[ "$STATUS" == "403" || "$STATUS" == "000" ]]; then
    pass "/metrics blocked (status: $STATUS)"
else
    fail "/metrics is accessible externally (status: $STATUS) — SECURITY RISK"
fi

# Test 6: HTTPS redirect (if running with TLS)
if [[ "${BASE_URL}" == https://* ]]; then
    info "HTTP → HTTPS redirect..."
    HTTP_URL="${BASE_URL/https:/http:}"
    STATUS=$(curl -sf -o /dev/null -w "%{http_code}" \
        --max-time "$TIMEOUT" --max-redirs 0 "$HTTP_URL/health/" 2>/dev/null || echo "000")
    if [[ "$STATUS" == "301" || "$STATUS" == "302" ]]; then
        pass "HTTP → HTTPS redirect: $STATUS"
    else
        fail "HTTP → HTTPS redirect: got $STATUS (expected 301/302)"
    fi
fi

# Test 7: Database connectivity (via health check component)
info "Database connectivity..."
if echo "$BODY" | grep -q '"database": {"ok": true'; then
    pass "Database: healthy"
else
    fail "Database: not healthy in health payload"
fi

# Test 8: Cache connectivity
info "Cache (Redis) connectivity..."
if echo "$BODY" | grep -q '"cache": {"ok": true'; then
    pass "Cache: healthy"
else
    fail "Cache: not healthy in health payload"
fi

echo "-------------------------------------------"
echo "Results: ${PASS} passed, ${FAIL} failed"
echo ""

if [[ $FAIL -gt 0 ]]; then
    echo -e "${RED}SMOKE TEST FAILED${NC}"
    exit 1
else
    echo -e "${GREEN}SMOKE TEST PASSED${NC}"
    exit 0
fi
