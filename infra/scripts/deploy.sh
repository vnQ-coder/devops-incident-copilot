#!/usr/bin/env bash
# DevOps Incident Copilot - Deploy/restart services
# Run from repo root. Expects Docker and (optionally) docker-compose.
# Usage: ./infra/scripts/deploy.sh [backend|frontend|all]

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
COMPOSE_DIR="$(cd "$SCRIPT_DIR/../docker" && pwd)"
COMPOSE_FILE="$COMPOSE_DIR/docker-compose.yml"

cd "$REPO_ROOT"

target="${1:-all}"

echo "[deploy] Building and starting services ($target)..."

case "$target" in
  backend)
    docker build -t devops-copilot-backend ./backend
    (cd "$COMPOSE_DIR" && docker compose up -d backend)
    ;;
  frontend)
    docker build -t devops-copilot-frontend ./frontend
    (cd "$COMPOSE_DIR" && docker compose up -d frontend)
    ;;
  all)
    (cd "$COMPOSE_DIR" && docker compose up -d --build)
    ;;
  *)
    echo "Usage: $0 [backend|frontend|all]"
    exit 1
    ;;
esac

echo "[deploy] Checking health..."
sleep 5
curl -sf http://localhost:8000/health && echo " Backend OK" || echo " Backend not ready"
curl -sf -o /dev/null http://localhost:3000 && echo "Frontend OK" || echo "Frontend not ready"

echo "[deploy] Done."
