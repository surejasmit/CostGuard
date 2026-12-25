import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.security import hash_password
from app.db.session import get_db
from app.models.user import User, UserRole
from app.schemas.auth import CreateUserRequest, UpdateUserRoleRequest, UserResponse
from app.services.audit import record_audit_event
from app.services.cache import api_cache, invalidate_org_cache
from app.services.entitlements import Feature, require_feature

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserResponse])
def list_org_users(
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> list[User]:
    return list(
        db.scalars(select(User).where(User.org_id == current_user.org_id).order_by(User.created_at))
    )


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_org_user(
    payload: CreateUserRequest,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> User:
    require_feature(db, current_user.org_id, Feature.TEAM_ROLES)
    if payload.role == UserRole.OWNER and current_user.role != UserRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only an organization owner can create another owner",
        )

    normalized_email = payload.email.lower().strip()
    if db.scalar(select(User).where(User.email == normalized_email)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists",
        )

    user = User(
        org_id=current_user.org_id,
        email=normalized_email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    db.flush()

    record_audit_event(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        action="user.create",
        target_type="user",
        target_id=str(user.id),
        details={"role": user.role.value},
    )
    db.commit()
    db.refresh(user)
    return user


@router.patch("/{user_id}/role", response_model=UserResponse)
def update_user_role(
    user_id: uuid.UUID,
    payload: UpdateUserRoleRequest,
    current_user: User = Depends(require_roles(UserRole.OWNER)),
    db: Session = Depends(get_db),
) -> User:
    require_feature(db, current_user.org_id, Feature.TEAM_ROLES)
    target = db.scalar(select(User).where(User.id == user_id, User.org_id == current_user.org_id))
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    previous_role = target.role.value
    target.role = payload.role
    record_audit_event(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        action="user.role_updated",
        target_type="user",
        target_id=str(target.id),
        details={"from": previous_role, "to": payload.role.value},
    )
    db.commit()
    db.refresh(target)
    api_cache.delete(f"user_auth:{user_id}")
    invalidate_org_cache(current_user.org_id)
    return target
