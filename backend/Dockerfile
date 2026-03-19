# DevOps Incident Copilot — Watchdog Backend
FROM python:3.12-slim

WORKDIR /app

# System deps for psycopg/asyncpg
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Application code
COPY app/ ./app/
COPY routes/ ./routes/
COPY services/ ./services/
COPY ai/ ./ai/
COPY models/ ./models/
COPY utils/ ./utils/
COPY auth/ ./auth/
COPY db/ ./db/
COPY workers/ ./workers/
COPY connectors/ ./connectors/
COPY detection/ ./detection/
COPY memory/ ./memory/
COPY notifications/ ./notifications/
COPY alembic/ ./alembic/
COPY alembic.ini .

ENV PYTHONPATH=/app
ENV BACKEND_PORT=8000
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
