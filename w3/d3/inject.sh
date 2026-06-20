#!/bin/bash
# inject.sh — Trigger the Cloudflare 2019 regex failure mode
# Usage: bash inject.sh
#
# Sends crafted HTTP requests with strings designed to trigger
# catastrophic backtracking in the evil regex middleware.

set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8080}"

echo "=== Cloudflare 2019 Regex CPU — Failure Injection ==="
echo "Target: $BASE_URL"
echo ""

# Verify service is up
if ! curl -sf "$BASE_URL/health" > /dev/null 2>&1; then
    echo "✗ Service is not running at $BASE_URL"
    echo "  Run: bash start_reproduction.sh"
    exit 1
fi

echo "✓ Service is healthy. Starting injection..."
echo ""

# Phase 1: Normal traffic baseline (10 seconds)
echo "[Phase 1] Normal traffic for 10s..."
for i in $(seq 1 20); do
    curl -s -o /dev/null -w "  Normal req $i: %{http_code} %{time_total}s\n" \
        "$BASE_URL/api/users/$((RANDOM % 1000))" &
    sleep 0.5
done
wait
echo ""

# Phase 2: Evil regex attack traffic (30 seconds)
echo "[Phase 2] ATTACK traffic — evil regex strings..."
EVIL_STRING=$(python3 -c "print('x' * 50)")

for i in $(seq 1 10); do
    echo "  Attack req $i: sending 'x' * 50 (no '=' char → triggers backtracking)..."
    timeout 10 curl -s -o /dev/null -w "  Attack req $i: %{http_code} %{time_total}s\n" \
        "$BASE_URL/api/users/$EVIL_STRING" &
done
echo "  (Requests will hang — CPU is being consumed by regex backtracking)"
wait
echo ""

# Phase 3: Recovery check
echo "[Phase 3] Recovery check..."
for i in $(seq 1 5); do
    curl -s -o /dev/null -w "  Recovery req $i: %{http_code} %{time_total}s\n" \
        "$BASE_URL/api/users/$((RANDOM % 1000))" &
    sleep 0.5
done
wait

echo ""
echo "=== Injection complete ==="
echo "Check timeline.json and metrics for results."
