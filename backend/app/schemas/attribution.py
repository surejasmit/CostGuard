import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.attribution import AttributionConfidence, AttributionMethod, OwnerType


class AttributionSettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    account_id: uuid.UUID
    tag_keys: list[str]
    cloudtrail_enabled: bool
    athena_enabled: bool
    cost_explorer_enabled: bool
    retention_days: int
    updated_at: datetime


class UpdateAttributionSettingsRequest(BaseModel):
    tag_keys: list[str] = Field(min_length=1, max_length=20)
    cloudtrail_enabled: bool = True
    athena_enabled: bool = False
    cost_explorer_enabled: bool = False
    retention_days: int = Field(default=90, ge=7, le=3650)


class OwnerMappingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    account_id: uuid.UUID
    raw_identity: str
    display_name: str
    team: str | None
    created_at: datetime
    updated_at: datetime


class CreateOwnerMappingRequest(BaseModel):
    raw_identity: str = Field(min_length=1, max_length=255)
    display_name: str = Field(min_length=1, max_length=255)
    team: str | None = Field(default=None, max_length=128)


class UpdateOwnerMappingRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=255)
    team: str | None = Field(default=None, max_length=128)


class OwnerDailyPoint(BaseModel):
    date: date
    estimated_cost_usd: Decimal
    waste_cost_usd: Decimal
    billed_cost_usd: Decimal | None = None


class OwnerCostItem(BaseModel):
    owner: str
    owner_types: list[OwnerType]
    resource_count: int
    estimated_monthly_cost_usd: Decimal
    waste_monthly_cost_usd: Decimal
    billed_monthly_cost_usd: Decimal | None = None
    variance_usd: Decimal | None = None
    variance_pct: Decimal | None = None
    share_pct: Decimal
    trend: list[OwnerDailyPoint]


class OwnersListResponse(BaseModel):
    account_id: uuid.UUID
    total: int
    limit: int
    offset: int
    total_estimated_cost_usd: Decimal
    total_waste_cost_usd: Decimal
    total_billed_cost_usd: Decimal | None = None
    unattributed_cost_usd: Decimal
    unattributed_share_pct: Decimal
    items: list[OwnerCostItem]


class LinkedFindingSummary(BaseModel):
    id: uuid.UUID
    resource_type: str
    reason: str
    risk_level: str
    estimated_monthly_savings_usd: Decimal
    recommended_action: str
    status: str


class AttributedResourceItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    resource_id: str
    resource_arn: str | None
    resource_type: str
    region: str
    owner: str
    owner_type: OwnerType
    method: AttributionMethod
    confidence: AttributionConfidence
    evidence_json: dict[str, Any]
    estimated_monthly_cost_usd: Decimal
    waste_monthly_cost_usd: Decimal
    first_seen: datetime
    last_verified: datetime
    findings: list[LinkedFindingSummary] = Field(default_factory=list)


class OwnerResourcesResponse(BaseModel):
    account_id: uuid.UUID
    owner: str
    total: int
    limit: int
    offset: int
    items: list[AttributedResourceItem]


class AttributionBreakdownBucket(BaseModel):
    key: str
    count: int
    pct: Decimal
    estimated_cost_usd: Decimal


class AttributionSummaryResponse(BaseModel):
    account_id: uuid.UUID
    total_resources: int
    attributed_resources: int
    unattributed_resources: int
    attributed_pct: Decimal
    unattributed_pct: Decimal
    total_estimated_cost_usd: Decimal
    unattributed_cost_usd: Decimal
    by_method: list[AttributionBreakdownBucket]
    by_confidence: list[AttributionBreakdownBucket]


class AttributionRefreshRequest(BaseModel):
    regions: list[str] | None = None


class AttributionRefreshResponse(BaseModel):
    account_id: uuid.UUID
    resources_inventoried: int
    owners_count: int
    regions_scanned: list[str]
    refreshed_at: datetime
    status: str = "completed"
    message_id: str | None = None


class OwnerDigestRequest(BaseModel):
    include_unattributed: bool = False


class OwnerDigestResponse(BaseModel):
    account_id: uuid.UUID
    owners_notified: int
    owners: list[str]
    deliveries_sent: int
    total_waste_usd: Decimal
