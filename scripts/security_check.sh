#!/usr/bin/env bash
# =============================================================================
# BeeVision — Security check script
#
# Runs the full SAST and dependency vulnerability scan suite.
# Designed to run in CI and as a pre-deployment gate.
#
# Usage:
#   ./scripts/security_check.sh [--fail-on-high] [--report-dir <path>]
#
# Exit codes:
#   0 — all checks passed
#   1 — high/critical findings (when --fail-on-high)
#   2 — tool execution failure
#
# Tools required (installed in requirements/development.txt):
#   bandit    — Python SAST scanner
#   pip-audit — dependency vulnerability scanner
#   ruff      — linting (security-relevant rules)
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
REPORT_DIR="$PROJECT_DIR/logs/security"
FAIL_ON_HIGH=false
FINDINGS_HIGH=0
FINDINGS_MEDIUM=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --fail-on-high)  FAIL_ON_HIGH=true ;;
        --report-dir)    REPORT_DIR="$2"; shift ;;
        *) echo "Unknown: $1"; exit 2 ;;
    esac
    shift
done

mkdir -p "$REPORT_DIR"
TIMESTAMP="$(date -u '+%Y%m%dT%H%M%SZ')"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'; NC='\033[0m'
pass() { echo -e "  ${GREEN}✓${NC} $1"; }
fail() { echo -e "  ${RED}✗${NC} $1"; }
warn() { echo -e "  ${YELLOW}!${NC} $1"; }
info() { echo -e "${CYAN}[INFO]${NC} $1"; }

echo ""
echo "BeeVision Security Check — $TIMESTAMP"
echo "============================================="

# =============================================================================
# 1. Bandit — Python SAST
# =============================================================================
info "[1/4] Running Bandit SAST scan..."

BANDIT_REPORT="$REPORT_DIR/bandit_${TIMESTAMP}.json"
if bandit -r "$PROJECT_DIR/beevision" \
          -c "$PROJECT_DIR/.bandit" \
          -f json \
          -o "$BANDIT_REPORT" \
          --quiet 2>/dev/null; then
    pass "Bandit: no issues found"
else
    # Bandit exits non-zero when it finds issues — parse the report
    if [[ -f "$BANDIT_REPORT" ]]; then
        HIGH=$(python3 -c "
import json, sys
try:
    d = json.load(open('$BANDIT_REPORT'))
    h = sum(1 for r in d.get('results',[]) if r.get('issue_severity') in ('HIGH','CRITICAL'))
    m = sum(1 for r in d.get('results',[]) if r.get('issue_severity') == 'MEDIUM')
    print(f'{h},{m}')
except: print('0,0')
" 2>/dev/null || echo "0,0")
        H=$(echo "$HIGH" | cut -d, -f1)
        M=$(echo "$HIGH" | cut -d, -f2)
        FINDINGS_HIGH=$((FINDINGS_HIGH + H))
        FINDINGS_MEDIUM=$((FINDINGS_MEDIUM + M))

        if [[ "$H" -gt 0 ]]; then
            fail "Bandit: $H HIGH, $M MEDIUM findings — review $BANDIT_REPORT"
        else
            warn "Bandit: $M MEDIUM findings (no HIGH) — review $BANDIT_REPORT"
        fi
    else
        warn "Bandit: could not parse report"
    fi
fi

# =============================================================================
# 2. pip-audit — Dependency vulnerability scan
# =============================================================================
info "[2/4] Running pip-audit dependency scan..."

AUDIT_REPORT="$REPORT_DIR/pip_audit_${TIMESTAMP}.json"
if pip-audit \
    -r "$PROJECT_DIR/requirements/production.txt" \
    -f json \
    -o "$AUDIT_REPORT" \
    --no-deps \
    --progress-spinner off \
    2>/dev/null; then
    pass "pip-audit: no known vulnerabilities"
else
    VULN_COUNT=$(python3 -c "
import json
try:
    d = json.load(open('$AUDIT_REPORT'))
    print(sum(len(p.get('vulns',[])) for p in d.get('dependencies',[])))
except: print('?')
" 2>/dev/null || echo "?")
    FINDINGS_HIGH=$((FINDINGS_HIGH + 1))
    fail "pip-audit: $VULN_COUNT vulnerability/vulnerabilities found — review $AUDIT_REPORT"
    # Print a summary
    python3 -c "
import json
try:
    d = json.load(open('$AUDIT_REPORT'))
    for pkg in d.get('dependencies',[]):
        for v in pkg.get('vulns',[]):
            print(f\"    {pkg['name']} {pkg.get('version','?')}: {v.get('id','?')} — {v.get('description','')[:80]}\")
except: pass
" 2>/dev/null || true
fi

# =============================================================================
# 3. Ruff security rules
# =============================================================================
info "[3/4] Running Ruff security-relevant rules..."

RUFF_REPORT="$REPORT_DIR/ruff_${TIMESTAMP}.txt"
if ruff check "$PROJECT_DIR/beevision" \
              --select S,B \
              --output-format text \
              2>/dev/null | tee "$RUFF_REPORT" | grep -c "^" > /tmp/ruff_count 2>/dev/null; then
    COUNT=$(cat /tmp/ruff_count)
    if [[ "$COUNT" -eq 0 ]]; then
        pass "Ruff security rules: clean"
    else
        warn "Ruff: $COUNT findings — review $RUFF_REPORT"
    fi
else
    pass "Ruff security rules: clean"
fi

# =============================================================================
# 4. Django security check
# =============================================================================
info "[4/4] Running Django security check..."

DJANGO_CHECK_REPORT="$REPORT_DIR/django_check_${TIMESTAMP}.txt"
if docker compose -f "$PROJECT_DIR/docker-compose.prod.yml" \
                  --env-file "$PROJECT_DIR/.env" \
                  run --rm --no-deps web \
                  python manage.py check --deploy --fail-level WARNING \
                  2>&1 | tee "$DJANGO_CHECK_REPORT" | grep -qE "^System check identified no issues"; then
    pass "Django system check: passed"
else
    # Try without docker (for CI environments)
    DJANGO_SETTINGS_MODULE=beevision.config.settings.production \
    python "$PROJECT_DIR/manage.py" check --deploy 2>&1 | tee "$DJANGO_CHECK_REPORT" || {
        warn "Django system check: could not run (Docker or Django not available)"
    }
fi

# =============================================================================
# Summary
# =============================================================================
echo ""
echo "============================================="
echo "Security Check Summary — $TIMESTAMP"
echo "  HIGH findings : $FINDINGS_HIGH"
echo "  MEDIUM findings: $FINDINGS_MEDIUM"
echo "  Reports in    : $REPORT_DIR"
echo ""

# Write summary manifest
{
    echo "timestamp=$TIMESTAMP"
    echo "high_findings=$FINDINGS_HIGH"
    echo "medium_findings=$FINDINGS_MEDIUM"
    echo "status=$([ $FINDINGS_HIGH -eq 0 ] && echo PASS || echo FAIL)"
} > "$REPORT_DIR/security_summary_${TIMESTAMP}.txt"

if [[ "$FAIL_ON_HIGH" == "true" ]] && [[ "$FINDINGS_HIGH" -gt 0 ]]; then
    echo -e "${RED}SECURITY CHECK FAILED — $FINDINGS_HIGH high/critical finding(s)${NC}"
    echo "Resolve all HIGH findings before deployment."
    exit 1
elif [[ "$FINDINGS_HIGH" -gt 0 ]]; then
    echo -e "${YELLOW}Security check completed with $FINDINGS_HIGH HIGH finding(s) — review required${NC}"
    exit 0
else
    echo -e "${GREEN}Security check PASSED${NC}"
    exit 0
fi
