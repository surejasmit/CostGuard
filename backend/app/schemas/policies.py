import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.remediation_policy import PolicyMode


class UpsertPolicyRequest(BaseModel):
    mode: PolicyMode = PolicyMode.NOTIFY
    grace_period_days: int = Field(default=7, ge=0, le=365)
    min_consecutive_scans: int = Field(default=2, ge=1, le=100)
    allow_medium_high_auto: bool = False
    max_actions_per_run: int = Field(default=10, ge=1, le=500)
    max_savings_per_run_usd: Decimal = Field(default=Decimal("500.00"), ge=0)
    excluded_tags: dict[str, str] = Field(default_factory=lambda: {"costguard:ignore": "true"})
    excluded_resource_ids: list[str] = Field(default_factory=list, max_length=500)
    scoped_owners: list[str] = Field(default_factory=list, max_length=200)
    notify_owner_before_auto: bool = True


class PolicyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    action_type: str
    mode: PolicyMode
    grace_period_days: int
    min_consecutive_scans: int
    allow_medium_high_auto: bool
    max_actions_per_run: int
    max_savings_per_run_usd: Decimal
    excluded_tags: dict[str, str]
    excluded_resource_ids: list[str]
    scoped_owners: list[str] = Field(default_factory=list)
    notify_owner_before_auto: bool = True
    created_at: datetime
    updated_at: datetime
