"""FastAPI application entry point — DevOps Incident Copilot Watchdog."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from routes.health import router as health_router
from routes.analyze import router as analyze_router
from routes.auth import router as auth_router
from routes.connectors import router as connectors_router
from routes.notifications import router as notifications_router
from routes.incidents import router as incidents_router
from routes.webhooks import router as webhooks_router
from routes.service_map import router as service_map_router
from routes.analytics import router as analytics_router
from utils.logging import configure_logging, get_logger

configure_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan: startup and shutdown."""
    settings = get_settings()
    logger.info("startup", backend_port=settings.backend_port)

    # --- Database connection check ---
    from db.engine import get_engine, get_session_factory
    get_engine()
    try:
        from sqlalchemy import text
        factory = get_session_factory()
        async with factory() as session:
            result = await session.execute(text("SELECT version()"))
            pg_version = result.scalar()
            logger.info("database_connected", version=pg_version, url=settings.database_url.split("@")[-1])
    except Exception as e:
        logger.error("database_connection_failed", error=str(e))

    # --- Redis connection check ---
    try:
        import redis as redis_lib
        r = redis_lib.Redis.from_url(settings.redis_url)
        r.ping()
        redis_info = r.info("server")
        logger.info("redis_connected", version=redis_info.get("redis_version", "unknown"), url=settings.redis_url)
        r.close()
    except Exception as e:
        logger.error("redis_connection_failed", error=str(e))

    yield

    from db.engine import close_engine
    await close_engine()
    logger.info("database_engine_closed")

    from ai.openrouter_client import _client as openrouter_client
    if openrouter_client and not openrouter_client.is_closed:
        await openrouter_client.aclose()

    logger.info("shutdown")


app = FastAPI(
    title="DevOps Incident Copilot API",
    description="AI-powered monitoring watchdog: anomaly detection, root cause analysis, incident memory, and alerting.",
    version="2.1.0",
    lifespan=lifespan,
)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Core routes
app.include_router(health_router)
app.include_router(auth_router)

# Analysis (upload + anomaly-triggered)
app.include_router(analyze_router)

# Monitoring
app.include_router(connectors_router)
app.include_router(incidents_router)
app.include_router(webhooks_router)

# Infrastructure
app.include_router(service_map_router)

# Notifications
app.include_router(notifications_router)

# Analytics
app.include_router(analytics_router)
