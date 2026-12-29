import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.models.finding import FindingStatus, RiskLevel


class FindingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    aws_account_id: uuid.UUID
    last_scan_id: uuid.UUID | None
    resource_id: str
    resource_arn: str | None
    region: str
    resource_type: str
    reason: str
    evidence: dict[str, Any]
    tags: dict[str, str]
    estimated_monthly_savings_usd: Decimal
    risk_level: RiskLevel
    recommended_action: str
    status: FindingStatus
    consecutive_scans: int
    first_seen_at: datetime
    last_seen_at: datetime
    created_at: datetime
    updated_at: datetime
    iac_managed: bool = False
    iac_provider: str | None = None
    iac_source: str | None = None
    iac_details: dict[str, Any] | None = None


class FindingListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    total_monthly_savings_usd: Decimal
    items: list[FindingResponse]


class FindingSummaryBucket(BaseModel):
    key: str
    count: int
    monthly_savings_usd: Decimal


class FindingsSummaryResponse(BaseModel):
    total_open_findings: int
    total_monthly_waste_usd: Decimal
    by_resource_type: list[FindingSummaryBucket]
    by_region: list[FindingSummaryBucket]
    by_risk_level: list[FindingSummaryBucket]


class UpdateFindingStatusRequest(BaseModel):
    status: FindingStatus


class BulkUpdateFindingStatusRequest(BaseModel):
    finding_ids: list[uuid.UUID]
    status: FindingStatus


class BulkUpdateFindingStatusResponse(BaseModel):
    updated_count: int
    status: FindingStatus
