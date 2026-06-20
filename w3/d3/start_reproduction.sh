#!/bin/bash
# start_reproduction.sh — Start the Cloudflare 2019 regex reproduction stack
# Usage: bash start_reproduction.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== Cloudflare 2019 Regex CPU Outage Reproduction ==="
echo "Starting reproduction stack..."

# Option 1: Docker-based
if command -v docker &> /dev/null; then
    echo "[Docker mode] Building and starting containers..."
    docker compose up -d --build
    echo "Waiting for healthcheck..."
    for i in $(seq 1 30); do
        if curl -sf http://localhost:8080/health > /dev/null 2>&1; then
            echo "✓ Service is healthy!"
            exit 0
        fi
        sleep 1
    done
    echo "✗ Service failed to start. Check logs: docker compose logs"
    exit 1
fi

# Option 2: Direct Python (fallback)
echo "[Python mode] Starting FastAPI app directly..."
echo "Installing dependencies..."
pip install -q fastapi uvicorn aiohttp

echo "Starting reproduction_app.py..."
python3 reproduction_app.py &
APP_PID=$!
echo "App PID: $APP_PID"

# Wait for health
for i in $(seq 1 30); do
    if curl -sf http://localhost:8080/health > /dev/null 2>&1; then
        echo "✓ Service is healthy!"
        echo "To stop: kill $APP_PID"
        exit 0
    fi
    sleep 1
done

echo "✗ Service failed to start."
kill $APP_PID 2>/dev/null
exit 1
