from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text

from app.api.v1 import (
    accounts,
    attribution,
    audit_logs,
    auth,
    billing,
    dashboard,
    findings,
    health,
    notifications,
    policies,
    remediations,
    scans,
    schedules,
    users,
)
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.middleware import SecurityHeadersMiddleware, limiter
from app.core.telemetry import PrometheusMiddleware, metrics_endpoint


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    settings = get_settings()
    if settings.ENVIRONMENT != "test":
        try:
            from app.db.session import engine
            from app.models.billing import BillingSupportQuery

            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
                if engine.dialect.name == "postgresql":
                    conn.execute(
                        text(
                            "ALTER TABLE organizations "
                            "ADD COLUMN IF NOT EXISTS grace_period_ends_at TIMESTAMPTZ"
                        )
                    )
                    conn.commit()
            BillingSupportQuery.__table__.create(bind=engine, checkfirst=True)
        except Exception as exc:
            import logging

            logging.getLogger(__name__).warning("Startup DB check failed: %s", type(exc).__name__)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)

    app = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url="/redoc" if settings.DEBUG else None,
        lifespan=_lifespan,
    )

    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    app.add_middleware(GZipMiddleware, minimum_size=500)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(PrometheusMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Request-ID",
            "X-Idempotency-Key",
            "X-CSRF-Token",
        ],
    )

    api_prefix = "/api/v1"
    app.include_router(health.router, prefix=api_prefix)
    app.include_router(auth.router, prefix=api_prefix)
    app.include_router(billing.router, prefix=api_prefix)
    app.include_router(users.router, prefix=api_prefix)
    app.include_router(accounts.router, prefix=api_prefix)
    app.include_router(attribution.router, prefix=api_prefix)
    app.include_router(scans.router, prefix=api_prefix)
    app.include_router(findings.router, prefix=api_prefix)
    app.include_router(schedules.router, prefix=api_prefix)
    app.include_router(policies.router, prefix=api_prefix)
    app.include_router(remediations.router, prefix=api_prefix)
    app.include_router(audit_logs.router, prefix=api_prefix)
    app.include_router(notifications.router, prefix=api_prefix)
    app.include_router(dashboard.router, prefix=api_prefix)
    app.add_api_route("/metrics", metrics_endpoint, methods=["GET"], include_in_schema=False)

    return app


app = create_app()
