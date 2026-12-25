import time

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db

router = APIRouter(prefix="/health", tags=["health"])

_READY_CACHE_TTL_SECONDS = 15.0
_last_ready_ok_at: float = 0.0


@router.get("/live")
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def readiness(db: Session = Depends(get_db)) -> dict[str, str]:
    global _last_ready_ok_at
    use_cache = get_settings().ENVIRONMENT != "test"
    now = time.monotonic()
    if use_cache and now - _last_ready_ok_at < _READY_CACHE_TTL_SECONDS:
        return {"status": "ready"}
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        _last_ready_ok_at = 0.0
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from exc
    if use_cache:
        _last_ready_ok_at = now
    return {"status": "ready"}
