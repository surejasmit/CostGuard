from decimal import Decimal

from pydantic import BaseModel

from app.schemas.findings import FindingSummaryBucket


class ScanTrendPoint(BaseModel):
    scan_id: str
    date: str
    monthly_savings_usd: Decimal
    findings_count: int


class AccountBreakdownBucket(BaseModel):
    account_id: str
    account_name: str
    aws_account_id: str | None
    count: int
    monthly_savings_usd: Decimal


class DashboardOverviewResponse(BaseModel):
    total_monthly_waste_usd: Decimal
    savings_realized_usd: Decimal
    open_findings_count: int
    pending_approvals_count: int
    connected_accounts_count: int
    trends: list[ScanTrendPoint]
    by_resource_type: list[FindingSummaryBucket]
    by_region: list[FindingSummaryBucket]
    by_account: list[AccountBreakdownBucket]
