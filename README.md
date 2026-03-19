# DevOps Incident Copilot

Production-grade SaaS design + implementation scaffold.

Primary capabilities:
- Upload logs
- Root-cause analysis
- Severity + confidence score
- Actionable fixes (with commands when applicable)
- Simple + advanced explanations

Docs:
- [`ARCHITECTURE.md`](./ARCHITECTURE.md)

Implementation roadmap:
- Phase 1–4: Architecture, Backend, AI pipeline, Frontend — done
- Phase 5: Integration (CORS, API status) — done
- Phase 6: Dockerization — done
- Phase 7: Deployment (Nginx, EC2, SSL scripts) — done
- Phase 8: Validation — done ([VALIDATION.md](./VALIDATION.md))

### Run backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate   # or .venv\Scripts\activate on Windows
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

- Health: [http://localhost:8000/health](http://localhost:8000/health)
- Analyze: `POST /api/analyze` with multipart `file` (e.g. `.log`, `.txt`). Set `OPENROUTER_API_KEY` (and optionally `OPENROUTER_MODEL`) in env to run the full LangGraph pipeline; otherwise a stub response is returned.

### Run frontend (Phase 4)

```bash
cd frontend
cp .env.example .env.local   # optional: set NEXT_PUBLIC_API_URL if backend is elsewhere
npm install
npm run dev
```

- App: [http://localhost:3000](http://localhost:3000)
- Upload a `.log` or `.txt` file; view analysis (severity, confidence, summary, advanced explanation, fixes with copyable commands).

### Docker Compose (full stack)

```bash
docker compose -f infra/docker/docker-compose.yml up --build -d
```

- Frontend: http://localhost:3000 — Backend: http://localhost:8000
- Optional: set `OPENROUTER_API_KEY` in env for real AI analysis
- Smoke test: `./infra/scripts/smoke-test.sh http://localhost:8000`

### Deployment (EC2 + Nginx + SSL)

1. **EC2 setup**: `./infra/scripts/setup-ec2.sh` (Docker, Nginx, app dir)
2. **Nginx**: Copy `infra/nginx/nginx.conf` to `/etc/nginx/sites-available/`, set `YOUR_DOMAIN`, enable site
3. **Deploy**: `./infra/scripts/deploy.sh all`
4. **SSL**: Set `DOMAIN` and `EMAIL`, run `./infra/scripts/ssl-renew.sh`, then enable HTTPS block in nginx config and reload

See [VALIDATION.md](./VALIDATION.md) for full validation steps.

### Run tests

- Backend: `cd backend && .venv/bin/python -m pytest tests/ -v`
- Frontend: `cd frontend && npm run lint`

