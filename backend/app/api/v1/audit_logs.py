from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.audit_log import AuditLog
from app.models.user import User, UserRole
from app.schemas.audit_logs import AuditLogListResponse, AuditLogResponse
from app.services.cache import api_cache, hash_cache_key

router = APIRouter(prefix="/audit-logs", tags=["audit-logs"])


@router.get("", response_model=AuditLogListResponse)
def list_audit_logs(
    action: str | None = Query(default=None),
    target_type: str | None = Query(default=None),
    event_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER)),
    db: Session = Depends(get_db),
) -> AuditLogListResponse:
    cache_key = (
        f"org:{current_user.org_id}:audit:"
        f"{hash_cache_key(action, target_type, event_status, limit, offset)}"
    )
    cached = api_cache.get(cache_key)
    if cached is not None:
        return cached

    filters = [AuditLog.org_id == current_user.org_id]
    if action:
        filters.append(AuditLog.action == action)
    if target_type:
        filters.append(AuditLog.target_type == target_type)
    if event_status:
        filters.append(AuditLog.status == event_status)

    rows = db.execute(
        select(AuditLog, func.count(AuditLog.id).over().label("_total_count"))
        .where(*filters)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    if rows:
        total = int(rows[0][1])
        items = [AuditLogResponse.model_validate(r[0]) for r in rows]
    else:
        total = int(db.scalar(select(func.count(AuditLog.id)).where(*filters)) or 0)
        items = []

    result = AuditLogListResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=items,
    )
    api_cache.set(cache_key, result, ttl_seconds=15.0)
    return result
