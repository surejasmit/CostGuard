import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.remediation_job import RemediationStatus


class DryRunRequest(BaseModel):
    finding_id: uuid.UUID


class DryRunResponse(BaseModel):
    finding_id: str
    dry_run: bool
    policy_decision: dict[str, Any]
    execution_plan: dict[str, Any]


class EvaluateAccountRequest(BaseModel):
    aws_account_id: uuid.UUID
    execute_auto: bool = True
    async_dispatch: bool | None = None


class ApproveRejectRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
    async_mode: bool | None = None


class RemediationJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    aws_account_id: uuid.UUID
    finding_id: uuid.UUID
    action_type: str
    idempotency_key: str
    status: RemediationStatus
    dry_run: bool
    requested_by_user_id: uuid.UUID | None
    approved_by_user_id: uuid.UUID | None
    approved_at: datetime | None
    decision_reason: str | None
    backup_ref: dict[str, Any]
    result_details: dict[str, Any]
    error_message: str | None
    executed_at: datetime | None
    rolled_back_at: datetime | None
    rolled_back_by_user_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
