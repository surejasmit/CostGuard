import logging
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from app.models.attribution import OwnerMapping
from app.scanners.base import ScanContext, with_backoff
from app.services.cloudtrail_attribution import _apply_owner_mapping

logger = logging.getLogger(__name__)


def _parse_cost_explorer_group_key(raw_key: str, tag_key: str) -> str:
    """Extract normalized owner key from Cost Explorer `TagKey$TagValue` group string."""
    prefix = f"{tag_key}$"
    if raw_key.startswith(prefix):
        val = raw_key[len(prefix) :].strip()
    elif "$" in raw_key:
        val = raw_key.split("$", 1)[1].strip()
    else:
        val = raw_key.strip()
    return val or "Unattributed"


def _normalize_ce_tag_keys(tag_keys: list[str]) -> list[str]:
    """Return user-activated cost-allocation tag keys usable in `ce:GetCostAndUsage`."""
    candidates: list[str] = []
    for k in tag_keys:
        cleaned = k.strip()
        if not cleaned or cleaned.lower() == "aws:createdby":
            # Include aws:createdBy after custom tag keys if present
            continue
        candidates.append(cleaned)
    if any(k.lower() == "aws:createdby" for k in tag_keys):
        candidates.append("aws:createdBy")
    return candidates or ["Owner"]


class CostExplorerReconciliationService:
    """Reconciles estimated owner costs against AWS Cost Explorer `GetCostAndUsage` by owner tag."""

    def fetch_monthly_billed_by_owner(
        self,
        ctx: ScanContext,
        *,
        tag_keys: list[str],
        mappings: dict[str, OwnerMapping] | None = None,
        as_of_date: date | None = None,
    ) -> tuple[dict[str, Decimal], dict[str, Any]]:
        """Query AWS Cost Explorer for current month-to-date unblended cost grouped by owner tag.

        Returns `(billed_by_owner_usd, metadata)` where missing permissions or unactivated billing
        tags degrade gracefully with an explicit status message in `metadata`.
        """
        ref_date = as_of_date or ctx.now.date()
        start_date = ref_date.replace(day=1)
        end_date = ref_date + timedelta(days=1)
        if end_date <= start_date:
            end_date = start_date + timedelta(days=1)

        try:
            # Cost Explorer API endpoint operates globally from us-east-1
            ce = ctx.client("ce", "us-east-1")
        except (ClientError, BotoCoreError, NotImplementedError) as exc:
            return {}, {"status": "unavailable", "reason": type(exc).__name__}

        for candidate_key in _normalize_ce_tag_keys(tag_keys):
            try:
                resp = with_backoff(
                    ce.get_cost_and_usage,
                    TimePeriod={"Start": start_date.isoformat(), "End": end_date.isoformat()},
                    Granularity="MONTHLY",
                    Metrics=["UnblendedCost"],
                    GroupBy=[{"Type": "TAG", "Key": candidate_key}],
                )
            except ClientError as exc:
                code = exc.response.get("Error", {}).get("Code", "")
                if code in {"AccessDeniedException", "AccessDenied", "UnauthorizedOperation"}:
                    return {}, {
                        "status": "access_denied",
                        "reason": (
                            "Grant ce:GetCostAndUsage to CostGuardScanRole to enable billed sync"
                        ),
                    }
                if code in {"DataUnavailableException", "ValidationException"}:
                    continue
                logger.warning("Cost Explorer GetCostAndUsage failed (%s): %s", candidate_key, code)
                return {}, {"status": "error", "reason": code or type(exc).__name__}
            except (BotoCoreError, NotImplementedError) as exc:
                return {}, {"status": "unavailable", "reason": type(exc).__name__}

            billed_by_owner: dict[str, Decimal] = {}
            for bucket in resp.get("ResultsByTime", []):
                for grp in bucket.get("Groups", []):
                    keys = grp.get("Keys", [])
                    if not keys:
                        continue
                    raw_owner = _parse_cost_explorer_group_key(str(keys[0]), candidate_key)
                    # Strip IAMUser:/AssumedRole: prefix when aws:createdBy is used
                    if ":" in raw_owner and raw_owner.lower().startswith(
                        ("iamuser:", "assumedrole:", "root:", "awsservice:")
                    ):
                        from app.services.attribution import parse_created_by_identity

                        parsed, _ = parse_created_by_identity(raw_owner)
                        raw_owner = parsed

                    if raw_owner != "Unattributed":
                        resolved_owner, _ = _apply_owner_mapping(raw_owner, mappings)
                    else:
                        resolved_owner = "Unattributed"

                    amount_str = grp.get("Metrics", {}).get("UnblendedCost", {}).get("Amount", "0")
                    amount = Decimal(str(amount_str)).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                    billed_by_owner[resolved_owner] = (
                        billed_by_owner.get(resolved_owner, Decimal("0.00")) + amount
                    )

            # Skip key if Cost Explorer returned zero billed groups for this tag
            non_empty = {k: v for k, v in billed_by_owner.items() if k != "Unattributed"}
            if non_empty:
                return billed_by_owner, {
                    "status": "reconciled",
                    "tag_key": candidate_key,
                    "period_start": start_date.isoformat(),
                    "period_end": end_date.isoformat(),
                }

        return {}, {
            "status": "no_active_billing_tag",
            "reason": (
                "Cost allocation tag has no billed groups yet. Remember AWS Billing tag "
                "activation takes ~24h and applies forward only."
            ),
        }
