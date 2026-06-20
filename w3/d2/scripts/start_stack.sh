#!/usr/bin/env bash
# start_stack.sh — Start the 10-service docker-compose stack
# Wire this to your actual docker-compose.yml

set -euo pipefail

COMPOSE_FILE="${1:-docker-compose.yml}"
PROJECT_NAME="aiops-w3d2"

echo "Starting stack with $COMPOSE_FILE..."

# Pull images first
docker compose -f "$COMPOSE_FILE" -p "$PROJECT_NAME" pull --ignore-pull-failures || true

# Start infrastructure first
docker compose -f "$COMPOSE_FILE" -p "$PROJECT_NAME" up -d \
  prometheus grafana alertmanager toxiproxy

echo "Waiting for infrastructure..."
sleep 10

# Start backing stores
docker compose -f "$COMPOSE_FILE" -p "$PROJECT_NAME" up -d \
  payments-db catalog-db cart-redis kafka-events zookeeper

echo "Waiting for databases..."
sleep 15

# Start microservices
docker compose -f "$COMPOSE_FILE" -p "$PROJECT_NAME" up -d \
  frontend api-gateway auth-svc checkout-svc payment-svc inventory-svc \
  notification-svc log-collector dns-resolver cache-svc

echo "Waiting for services..."
sleep 15

# Start chaos tools
docker compose -f "$COMPOSE_FILE" -p "$PROJECT_NAME" up -d pumba

echo "Waiting for all healthchecks..."
# Wait for all services with healthcheck to be healthy
for i in {1..60}; do
    unhealthy=$(docker compose -f "$COMPOSE_FILE" -p "$PROJECT_NAME" ps --filter "health=unhealthy" --format "{{.Name}}" | wc -l)
    starting=$(docker compose -f "$COMPOSE_FILE" -p "$PROJECT_NAME" ps --filter "health=starting" --format "{{.Name}}" | wc -l)
    if [[ "$unhealthy" -eq 0 && "$starting" -eq 0 ]]; then
        echo "All services healthy!"
        break
    fi
    echo "  Waiting... (unhealthy: $unhealthy, starting: $starting)"
    sleep 5
done

# Final status
docker compose -f "$COMPOSE_FILE" -p "$PROJECT_NAME" ps

echo "Stack started. AIOps API at http://localhost:8000"