import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.notification_channel import NotificationChannelType


class CreateNotificationChannelRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    channel_type: NotificationChannelType
    target: str = Field(min_length=5, max_length=1024)
    enabled: bool = True
    notify_on_scan_summary: bool = True
    notify_on_approval_request: bool = True
    notify_on_action_result: bool = True
    notify_on_failure: bool = True

    @model_validator(mode="after")
    def validate_target(self) -> "CreateNotificationChannelRequest":
        val = self.target.strip()
        if self.channel_type == NotificationChannelType.SLACK and not val.startswith("https://"):
            raise ValueError("Slack webhook URL must start with https://")
        if self.channel_type == NotificationChannelType.EMAIL and "@" not in val:
            raise ValueError("Valid email address required for email channel")
        self.target = val
        return self


class UpdateNotificationChannelRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    enabled: bool | None = None
    notify_on_scan_summary: bool | None = None
    notify_on_approval_request: bool | None = None
    notify_on_action_result: bool | None = None
    notify_on_failure: bool | None = None


class NotificationChannelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    name: str
    channel_type: NotificationChannelType
    target_preview: str
    enabled: bool
    notify_on_scan_summary: bool
    notify_on_approval_request: bool
    notify_on_action_result: bool
    notify_on_failure: bool
    created_at: datetime
    updated_at: datetime
