# DevOps Incident Copilot - Phase 1 Architecture

This document captures the system design for **DevOps Incident Copilot**, including the frontend, backend, AI pipeline (LangGraph), storage, security, observability, and deployment approach.

## 1. Goals and Non-Goals

Goals:
- Upload raw logs (docker/system/application logs)
- Produce deterministic **structured JSON** output including:
  - Root cause analysis
  - Severity
  - Actionable fixes (with commands when feasible)
  - Confidence score
  - Simple + advanced explanations

Non-goals (Phase 1):
- No asynchronous job orchestration yet (sync analysis for initial MVP)
- No vector database for learning yet
- No multi-tenant fine-tuning or long-term memory

## 2. High-Level Architecture

Components:
- **Frontend (Next.js, App Router + Tailwind UI style)**
  - Upload UI and results dashboard
  - Calls backend via a single API base URL
- **Gateway/Reverse Proxy (Nginx + TLS)**
  - Routes requests to frontend and backend
  - Enforces HTTPS and rate limits (where configured)
- **Backend (FastAPI, modular layout)**
  - Validates uploads
  - Stores logs in S3-compatible storage
  - Runs the LangGraph pipeline and returns structured JSON
- **AI Layer (LangGraph + OpenRouter)**
  - Multi-step pipeline:
    1. Log Cleaner
    2. Error Classifier
    3. Pattern Extractor
    4. Root Cause Analyzer
    5. Fix Generator
    6. Response Formatter
- **Storage**
  - **S3-compatible** object storage for raw logs
  - **Redis** for caching (and later queues for async processing)

Local flow:
- User uploads file -> frontend -> backend `POST /api/analyze`
- Backend validates + stores logs -> runs AI graph -> returns JSON

## 3. AI Pipeline (LangGraph) - Mandatory Multi-Step

The AI layer is implemented as a **LangGraph graph** (no single-prompt shortcut).

State carried through the graph includes (example names):
- `cleaned_log`
- `classification`
- `patterns`
- `root_cause`
- `fixes`
- `formatted`

### Confidence score logic (high level)

Confidence is computed by the backend using evidence signals, not by trusting the model blindly. The model outputs must be structured and validated; confidence is influenced by:
- Presence of error evidence (stack trace lines, error codes, known failure signatures)
- Agreement/consistency across steps (e.g., classifier + root cause align)
- Whether fixes are grounded in patterns (not generic advice)
- Whether required fields parse and validate successfully

## 4. API Contract (Key Endpoint)

`POST /api/analyze`
- Request: `multipart/form-data` with field `file`
- Success: returns analysis JSON with:
  - `id`
  - `severity`
  - `confidence` (0.0 - 1.0)
  - `summary`
  - `explanation_advanced`
  - `root_cause`
  - `fixes[]` (title/description/command)
  - `metadata` (filename/size)

Error shape:
- `{ "error": true, "code": "...", "message": "..." }`

## 5. Security Requirements (Phase 1)

Upload controls:
- Validate file extension and MIME type
- Enforce maximum upload size (configurable)
- Sanitize content before sending to LLM:
  - strip null bytes
  - cap maximum characters/tokens submitted

Abuse prevention:
- Rate limiting on the backend (and optionally at Nginx)

Secrets:
- All secrets are loaded from environment variables only (never in frontend)

Transport:
- Production runs behind Nginx with HTTPS only

## 6. Observability (Phase 1)

Logging:
- Structured logs with `request_id` and timing
- Log each pipeline step start/end in the backend

Errors:
- Return stable API error codes
- Log full stack traces server-side only

Metrics:
- Optional; can be added in Phase 6/7 with Prometheus if desired

## 7. Deployment Approach (AWS EC2)

Target:
- Deploy frontend and backend on EC2
- Use Nginx reverse proxy
- Use Let’s Encrypt for SSL certificates

Production operational requirements:
- Automatic restarts for services (Docker restart policies or systemd)
- Health checks for backend (and optionally frontend)
- Port conflict awareness during local and production binding

## 8. Phase 1 Validation Notes (Local)

Planned ports:
- Frontend: `3000`
- Backend: `8000`
- Redis: `6379` (container) mapped to an alternate host port if host is occupied
- MinIO: `9000/9001`
- Nginx: `80/443`

Local port check result (this machine):
- `6379` is already in use by a local Redis process.
- Plan: map Docker Redis container port `6379` to host port `6380` during local development.
- Ports `80`, `443`, `3000`, `8000`, `9000`, `9001` were free at the time of check.

## 9. OpenRouter Assumptions (Phase 1)

OpenRouter:
- Base URL: configurable via environment
- Model: a single model across all LangGraph nodes for simplicity
- Parameters: `temperature=0` for more deterministic structured outputs (enforced server-side)

Chosen model for Phase 1 (recorded assumption):
- `openai/gpt-4o-mini` via OpenRouter (override via env)

## 10. Storage/Queue Assumptions (Phase 1)

S3-compatible storage:
- For local development: MinIO (via docker-compose in Phase 6)
- For production: AWS S3

Redis:
- For local development: docker-compose Redis mapped to free host port (e.g., `6380`)
- For Phase 1 sync MVP: primarily used for caching analysis results by `id` (queue reserved for later phases)

## 11. Phase 1 Decision: Synchronous Analysis

Phase 1 MVP runs analysis synchronously in the request/response cycle.

Later phases can introduce:
- Background queue + polling or WebSocket
- Result persistence and status endpoints

