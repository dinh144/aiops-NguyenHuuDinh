#!/usr/bin/env bash
# synthetic_probe.sh — external steady-state probe
# Usage: synthetic_probe.sh <endpoint> [log_file]
# Logs: timestamp pass/fail latency_ms http_code

set -euo pipefail

ENDPOINT="${1:-http://localhost:8080/checkout/health}"
LOG_FILE="${2:-probe.log}"
INTERVAL="${3:-5}"

echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] Starting probe to $ENDPOINT, logging to $LOG_FILE, interval ${INTERVAL}s"

while true; do
    ts=$(date -u +%s)
    start=$(date +%s%N)
    
    # Use curl with 2s timeout, follow redirects, silent
    code=$(curl -s -o /dev/null -w "%{http_code}" --max-time 2 "$ENDPOINT" 2>/dev/null || echo "000")
    
    end=$(date +%s%N)
    latency_ms=$(( (end - start) / 1000000 ))
    
    if [[ "$code" == "200" && "$latency_ms" -lt 500 ]]; then
        echo "$ts pass $latency_ms" >> "$LOG_FILE"
    else
        echo "$ts fail $code $latency_ms" >> "$LOG_FILE"
    fi
    
    sleep "$INTERVAL"
done