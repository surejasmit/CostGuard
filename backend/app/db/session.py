import logging
import ssl
import time
from collections.abc import Generator
from typing import Any

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

connect_args: dict[str, Any] = {}
engine_kwargs: dict[str, Any] = {"pool_pre_ping": True}

if settings.DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}
else:
    # Recycle connections cleanly across Neon scale-to-zero suspends with tuned pool
    engine_kwargs["pool_recycle"] = 180
    engine_kwargs["pool_size"] = 10
    engine_kwargs["max_overflow"] = 20
    if settings.DATABASE_URL.startswith("postgresql+pg8000://"):
        if "localhost" not in settings.DATABASE_URL and "127.0.0.1" not in settings.DATABASE_URL:
            connect_args["ssl_context"] = ssl.create_default_context()
    elif "-pooler" in settings.DATABASE_URL:
        # Neon pooled (-pooler) uses PgBouncer transaction mode; disable prepared statements
        connect_args["prepare_threshold"] = None

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    **engine_kwargs,
)


@event.listens_for(engine, "before_cursor_execute")
def _before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
    conn.info.setdefault("_query_start", []).append(time.perf_counter())


@event.listens_for(engine, "after_cursor_execute")
def _after_cursor_execute(conn, cursor, statement, parameters, context, executemany):
    starts = conn.info.get("_query_start")
    if starts:
        elapsed_ms = (time.perf_counter() - starts.pop()) * 1000
        if elapsed_ms > 250:
            compact_sql = " ".join(statement.split())[:160]
            logger.warning("Slow SQL query (%.1fms): %s", elapsed_ms, compact_sql)


SessionLocal = sessionmaker(
    autocommit=False, autoflush=False, expire_on_commit=False, bind=engine
)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
