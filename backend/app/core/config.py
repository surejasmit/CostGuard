from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[3]
_BACKEND_ROOT = Path(__file__).resolve().parents[2]

try:
    import psycopg  # noqa: F401

    _PSYCOPG_AVAILABLE = True
except Exception:
    _PSYCOPG_AVAILABLE = False


def normalize_postgres_url(url: str) -> str:
    """Normalize Postgres URLs for SQLAlchemy (psycopg v3, or pure-Python pg8000 fallback)."""
    if not url.startswith(("postgres://", "postgresql://", "postgresql+psycopg://")):
        return url

    if _PSYCOPG_AVAILABLE:
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    # Pure-Python pg8000 fallback (uses ssl_context in connect_args instead of libpq query params)
    parts = urlsplit(url)
    filtered_q = [
        (k, v) for k, v in parse_qsl(parts.query) if k.lower() not in {"sslmode", "channel_binding"}
    ]
    return urlunsplit(
        ("postgresql+pg8000", parts.netloc, parts.path, urlencode(filtered_q), parts.fragment)
    )


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(
            _REPO_ROOT / ".env",
            _REPO_ROOT / ".env.local",
            _BACKEND_ROOT / ".env",
            _BACKEND_ROOT / ".env.local",
        ),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "CostGuard"
    ENVIRONMENT: str = "local"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    DATABASE_URL: str = (
        "postgresql+psycopg://costguard:costguard_local_dev@localhost:5432/costguard"
    )
    DATABASE_URL_UNPOOLED: str | None = None

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def _normalize_db_url(cls, v: str) -> str:
        return normalize_postgres_url(v) if isinstance(v, str) else v

    @field_validator("DATABASE_URL_UNPOOLED", mode="before")
    @classmethod
    def _normalize_unpooled_url(cls, v: str | None) -> str | None:
        return normalize_postgres_url(v) if isinstance(v, str) and v else v

    JWT_SECRET_KEY: str = "dev-only-change-me-32-bytes-minimum-secret"  # noqa: S105
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"
    OAUTH_ENABLED: bool = False
    TOTP_ENABLED: bool = False
    LOGIN_LOCKOUT_THRESHOLD: int = 5
    LOGIN_LOCKOUT_MINUTES: int = 15
    AUTH_ACTION_TOKEN_TTL_MINUTES: int = 60

    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    AWS_REGION: str = "us-east-1"
    AWS_PROFILE: str | None = None
    AWS_ENDPOINT_URL: str | None = None
    AWS_ACCESS_KEY_ID: str | None = None
    AWS_SECRET_ACCESS_KEY: str | None = None

    COSTGUARD_PLATFORM_PRINCIPAL_ARN: str = "arn:aws:iam::000000000000:root"
    KMS_KEY_ALIAS: str = "alias/costguard-data-key"
    CFN_TEMPLATE_S3_URL: str = (
        "https://costguard-cfn-templates.s3.us-east-1.amazonaws.com/costguard-onboarding.yaml"
    )
    CFN_STACK_NAME: str = "CostGuard-Onboarding"

    SQS_SCAN_QUEUE_URL: str = "http://localhost:4566/000000000000/costguard-scan-jobs"
    SQS_SCAN_QUEUE_ARN: str = "arn:aws:sqs:us-east-1:000000000000:costguard-scan-jobs"
    SCAN_ASYNC_ENABLED: bool = False

    SQS_REMEDIATION_QUEUE_URL: str = "http://localhost:4566/000000000000/costguard-remediation-jobs"
    REMEDIATION_ASYNC_ENABLED: bool = False

    SQS_ATTRIBUTION_QUEUE_URL: str = "http://localhost:4566/000000000000/costguard-attribution-jobs"
    ATTRIBUTION_ASYNC_ENABLED: bool = False
    CLOUDTRAIL_LOOKUP_MIN_INTERVAL_SECONDS: float = 0.55
    ATHENA_CLOUDTRAIL_DATABASE: str = ""
    ATHENA_CLOUDTRAIL_TABLE: str = ""
    ATHENA_OUTPUT_LOCATION: str = ""

    EVENTBRIDGE_SCHEDULER_ENABLED: bool = False
    EVENTBRIDGE_SCHEDULER_GROUP: str = "costguard-scans"
    EVENTBRIDGE_ROLE_ARN: str = "arn:aws:iam::000000000000:role/CostGuardSchedulerRole"

    FRONTEND_BASE_URL: str = "http://localhost:5173"
    EMAIL_FROM: str | None = None
    BILLING_SUPPORT_EMAIL: str = "support@saveyourcred.com"
    SES_SENDER_EMAIL: str = "alerts@costguard.local"
    NOTIFICATIONS_ENABLED: bool = True

    # Optional transactional email providers (preferred over SES sandbox in cloud deploys)
    RESEND_API_KEY: str | None = None
    GMAIL_CLIENT_ID: str | None = None
    GMAIL_CLIENT_SECRET: str | None = None
    GMAIL_REFRESH_TOKEN: str | None = None
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_USE_TLS: bool = True

    RATE_LIMIT_AUTH: str = "20/minute"
    RATE_LIMIT_DEFAULT: str = "120/minute"

    # Upstash Redis (REST)
    UPSTASH_REDIS_REST_URL: str | None = None
    UPSTASH_REDIS_REST_TOKEN: str | None = None
    REDIS_KEY_PREFIX: str = "costguard"
    REDIS_ENABLED: bool = True

    # Razorpay Subscriptions (test mode enforced by default; secrets strictly via env vars)
    RAZORPAY_KEY_ID: str | None = None
    RAZORPAY_KEY_SECRET: str | None = None
    RAZORPAY_WEBHOOK_SECRET: str | None = None
    RAZORPAY_TEST_MODE_ONLY: bool = True
    RAZORPAY_PLAN_ID_GROWTH_MONTHLY_INR: str | None = None
    RAZORPAY_PLAN_ID_GROWTH_ANNUAL_INR: str | None = None
    RAZORPAY_PLAN_ID_TEAM_MONTHLY_INR: str | None = None
    RAZORPAY_PLAN_ID_TEAM_ANNUAL_INR: str | None = None
    RAZORPAY_PLAN_ID_GROWTH_MONTHLY_USD: str | None = None
    RAZORPAY_PLAN_ID_GROWTH_ANNUAL_USD: str | None = None
    RAZORPAY_PLAN_ID_TEAM_MONTHLY_USD: str | None = None
    RAZORPAY_PLAN_ID_TEAM_ANNUAL_USD: str | None = None

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: Any) -> list[str]:
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        if isinstance(v, list):
            return v
        return []


@lru_cache
def get_settings() -> Settings:
    return Settings()
