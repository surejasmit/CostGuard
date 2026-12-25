import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_notification_service, require_roles
from app.db.session import get_db
from app.models.notification_channel import NotificationChannel, NotificationChannelType
from app.models.user import User, UserRole
from app.schemas.notifications import (
    CreateNotificationChannelRequest,
    NotificationChannelResponse,
    UpdateNotificationChannelRequest,
)
from app.services.audit import record_audit_event
from app.services.entitlements import Feature, require_feature
from app.services.notifications import NotificationService, mask_target

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationChannelResponse])
def list_channels(
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER)),
    db: Session = Depends(get_db),
) -> list[NotificationChannel]:
    return list(
        db.scalars(
            select(NotificationChannel)
            .where(NotificationChannel.org_id == current_user.org_id)
            .order_by(NotificationChannel.created_at.desc())
        )
    )


@router.post("", response_model=NotificationChannelResponse, status_code=status.HTTP_201_CREATED)
def create_channel(
    payload: CreateNotificationChannelRequest,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    notifications: NotificationService = Depends(get_notification_service),
) -> NotificationChannel:
    if payload.channel_type == NotificationChannelType.SLACK:
        require_feature(db, current_user.org_id, Feature.SLACK_ALERTS)
    channel_id = uuid.uuid4()
    channel = NotificationChannel(
        id=channel_id,
        org_id=current_user.org_id,
        name=payload.name.strip(),
        channel_type=payload.channel_type,
        target_encrypted=notifications.encrypt_target(
            current_user.org_id, channel_id, payload.target
        ),
        target_preview=mask_target(payload.channel_type, payload.target),
        enabled=payload.enabled,
        notify_on_scan_summary=payload.notify_on_scan_summary,
        notify_on_approval_request=payload.notify_on_approval_request,
        notify_on_action_result=payload.notify_on_action_result,
        notify_on_failure=payload.notify_on_failure,
    )
    db.add(channel)
    record_audit_event(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        action="notification_channel.created",
        target_type="notification_channel",
        target_id=str(channel_id),
        details={"channel_type": payload.channel_type.value, "name": channel.name},
    )
    db.commit()
    db.refresh(channel)
    return channel


@router.patch("/{channel_id}", response_model=NotificationChannelResponse)
def update_channel(
    channel_id: uuid.UUID,
    payload: UpdateNotificationChannelRequest,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> NotificationChannel:
    channel = db.scalar(
        select(NotificationChannel).where(
            NotificationChannel.id == channel_id,
            NotificationChannel.org_id == current_user.org_id,
        )
    )
    if not channel:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Notification channel not found"
        )
    if channel.channel_type == NotificationChannelType.SLACK:
        require_feature(db, current_user.org_id, Feature.SLACK_ALERTS)

    for field in (
        "name",
        "enabled",
        "notify_on_scan_summary",
        "notify_on_approval_request",
        "notify_on_action_result",
        "notify_on_failure",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(channel, field, val.strip() if isinstance(val, str) else val)

    db.commit()
    db.refresh(channel)
    return channel


@router.post("/{channel_id}/test", response_model=dict[str, str])
def test_channel(
    channel_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    notifications: NotificationService = Depends(get_notification_service),
) -> dict[str, str]:
    channel = db.scalar(
        select(NotificationChannel).where(
            NotificationChannel.id == channel_id,
            NotificationChannel.org_id == current_user.org_id,
        )
    )
    if not channel:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Notification channel not found"
        )
    if channel.channel_type == NotificationChannelType.SLACK:
        require_feature(db, current_user.org_id, Feature.SLACK_ALERTS)
    notifications.send_to_channel(
        channel,
        subject="CostGuard Test Alert",
        text="Your CostGuard notification channel is configured and working.",
    )
    return {"status": "sent"}


@router.delete("/{channel_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_channel(
    channel_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> None:
    channel = db.scalar(
        select(NotificationChannel).where(
            NotificationChannel.id == channel_id,
            NotificationChannel.org_id == current_user.org_id,
        )
    )
    if not channel:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Notification channel not found"
        )
    db.delete(channel)
    db.commit()
