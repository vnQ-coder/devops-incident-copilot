#!/usr/bin/env bash
# DevOps Incident Copilot - Smoke test (health + optional analyze)
# Usage: ./infra/scripts/smoke-test.sh [BASE_URL]
# Example: ./infra/scripts/smoke-test.sh http://localhost:8000

set -e

BASE_URL="${1:-http://localhost:8000}"
HEALTH_URL="$BASE_URL/health"
ANALYZE_URL="$BASE_URL/api/analyze"

echo "[smoke] Testing $BASE_URL..."

# Health check
echo -n "[smoke] GET /health ... "
resp=$(curl -sf -w "\n%{http_code}" "$HEALTH_URL") || { echo "FAIL (curl failed)"; exit 1; }
code=$(echo "$resp" | tail -n1)
body=$(echo "$resp" | sed '$d')
if [ "$code" = "200" ] && echo "$body" | grep -q "ok"; then
    echo "OK ($code)"
else
    echo "FAIL (code=$code body=$body)"
    exit 1
fi

# Optional: POST a tiny log file (creates temp file)
TMPLOG=$(mktemp)
trap "rm -f $TMPLOG" EXIT
echo "2024-01-15 10:00:00 ERROR Test log line for smoke test" > "$TMPLOG"
echo -n "[smoke] POST /api/analyze ... "
code=$(curl -sf -w "%{http_code}" -o /tmp/smoke-analyze-out.json -X POST -F "file=@$TMPLOG" "$ANALYZE_URL") || true
if [ "$code" = "200" ] || [ "$code" = "201" ]; then
    echo "OK ($code)"
    if command -v jq &>/dev/null; then
        jq -r '.id // .message // .' /tmp/smoke-analyze-out.json | head -1
    fi
else
    echo "HTTP $code (check /tmp/smoke-analyze-out.json)"
fi

echo "[smoke] Done."
