# DevOps Incident Copilot – Validation Guide

This document describes how to validate the full system end-to-end (Phase 8).

## Prerequisites

- Backend: Python 3.11+, venv, dependencies installed
- Frontend: Node 20+, npm install
- Optional: Docker and Docker Compose for full stack

## 1. Backend only

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

- Open http://localhost:8000/health → expect `{"status":"ok"}`
- Open http://localhost:8000/docs → Swagger UI loads
- Run tests: `pytest tests/ -v`

## 2. Frontend only (against running backend)

```bash
# Terminal 1: backend (see above)
# Terminal 2:
cd frontend
cp .env.example .env.local   # NEXT_PUBLIC_API_URL=http://localhost:8000
npm install && npm run dev
```

- Open http://localhost:3000
- Footer should show "Backend connected" when backend is reachable
- Upload a `.log` or `.txt` file (e.g. a few lines of text) → loading → result or stub

## 3. Full stack with Docker Compose

```bash
# From repo root; optional: export OPENROUTER_API_KEY=... for real AI
docker compose -f infra/docker/docker-compose.yml up --build -d
```

- Frontend: http://localhost:3000
- Backend: http://localhost:8000/health
- Redis: localhost:6380 (host) → 6379 (container)
- MinIO: http://localhost:9000 (console 9001)

Smoke test:

```bash
chmod +x infra/scripts/smoke-test.sh
./infra/scripts/smoke-test.sh http://localhost:8000
```

## 4. Failure scenarios

- **Backend down**: Frontend shows "Backend unreachable"; upload fails with network error
- **Invalid file**: Upload `.exe` or >10MB → expect validation error message
- **Missing OPENROUTER_API_KEY**: Analysis returns stub response (no error)

## 5. Production checklist (after EC2 + Nginx + SSL)

- [ ] Nginx config: replace YOUR_DOMAIN; enable HTTPS server block
- [ ] CORS_ORIGINS set to frontend origin (e.g. https://app.example.com)
- [ ] NEXT_PUBLIC_API_URL set to backend URL (e.g. https://api.example.com or same host /api)
- [ ] Health checks: backend and frontend respond; Nginx returns 200 for / and /health
- [ ] SSL: certbot certificate present; nginx -t && systemctl reload nginx
- [ ] Services restart on reboot (Docker restart policy or systemd)
