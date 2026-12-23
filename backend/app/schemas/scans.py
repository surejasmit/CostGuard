import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.scan_job import ScanStatus, ScanTrigger


class TriggerScanRequest(BaseModel):
    aws_account_id: uuid.UUID
    regions: list[str] | None = Field(default=None, max_length=50)


class ScanJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    aws_account_id: uuid.UUID
    triggered_by_user_id: uuid.UUID | None
    trigger: ScanTrigger
    status: ScanStatus
    regions_scanned: list[str]
    findings_count: int
    total_monthly_savings_usd: Decimal
    region_errors: dict[str, str]
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
