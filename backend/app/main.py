"""EduBridge FastAPI application entrypoint."""
from __future__ import annotations

import logging
import logging.config
import sys
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from sqlalchemy import text
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.router import api_router
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.errors import register_exception_handlers
from app.schemas.common import HealthResponse

logger = logging.getLogger("edubridge")


def configure_logging(settings) -> None:
    """Configure structured logging based on environment."""
    log_config = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "json": {
                "()": "pythonjsonlogger.jsonlogger.JsonFormatter",
                "format": "%(asctime)s %(name)s %(levelname)s %(message)s",
                "timestamp": True,
            },
            "console": {
                "format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            },
        },
        "handlers": {
            "default": {
                "class": "logging.StreamHandler",
                "formatter": settings.log_format if settings.log_format in ("json", "console") else "console",
                "stream": sys.stdout,
            },
        },
        "root": {
            "level": settings.log_level_enum,
            "handlers": ["default"],
        },
        "loggers": {
            "uvicorn": {"level": "INFO", "handlers": ["default"], "propagate": False},
            "uvicorn.access": {"level": "INFO", "handlers": ["default"], "propagate": False},
            "sqlalchemy.engine": {"level": "WARNING" if settings.is_production else "INFO"},
        },
    }
    logging.config.dictConfig(log_config)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.seed_demo_data and not settings.is_production:
        from app.services import seed_service

        db = SessionLocal()
        try:
            result = seed_service.ensure_seed(db)
            if result.get("seeded"):
                logger.info("Demo data seeded.")
        except Exception:  # pragma: no cover - startup must not crash on demo data
            logger.exception("Demo seeding failed; continuing without seed data.")
            db.rollback()
        finally:
            db.close()

    # Start idempotent deadline scheduler (missing daily reports at 03:00).
    try:
        from app.services.scheduler_service import start_scheduler, stop_scheduler

        start_scheduler()
    except Exception:
        logger.exception("Scheduler failed to start; deadline checks may be delayed.")
        stop_scheduler = None  # type: ignore

    yield
    try:
        if 'stop_scheduler' in locals() and stop_scheduler:
            stop_scheduler()
    except Exception:
        pass


def create_app() -> FastAPI:
    # Configure logging first
    from app.core.config import settings
    configure_logging(settings)

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description=(
            "Educational consulting platform API: authentication, RBAC, scheduling, "
            "daily study reports, parent portal, notifications and analytics."
        ),
        lifespan=lifespan,
        docs_url="/docs" if not settings.is_production else None,
        redoc_url="/redoc" if not settings.is_production else None,
    )

    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-Request-ID", "Accept", "Accept-Language"],
        )
    hosts = settings.trusted_host_list
    if hosts and hosts != ["*"]:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)
    elif settings.is_production:
        logger.warning("TRUSTED_HOSTS is wildcard in production; set explicit hosts.")
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        # HSTS for production (only if behind HTTPS)
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_v1_prefix)

    @app.get("/health", response_model=HealthResponse, tags=["Health"])
    def health() -> dict:
        database = "ok"
        try:
            db = SessionLocal()
            try:
                db.execute(text("SELECT 1"))
            finally:
                db.close()
        except Exception:
            database = "unavailable"
        return {
            "status": "ok" if database == "ok" else "degraded",
            "database": database,
            "environment": settings.environment,
            "version": "0.1.0",
        }

    @app.get("/", tags=["Health"])
    def root() -> dict:
        return {
            "name": settings.app_name,
            "docs": "/docs" if not settings.is_production else None,
            "api": settings.api_v1_prefix,
        }

    return app


app = create_app()
