import logging
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.attribution import ResourceAttribution
from app.models.aws_account import AWSAccount
from app.models.finding import Finding, FindingStatus
from app.services.attribution import UNATTRIBUTED_OWNER
from app.services.audit import record_audit_event
from app.services.notifications import NotificationService

logger = logging.getLogger(__name__)


class OwnerDigestService:
    """Sends weekly per-owner Slack/email waste digests summarizing resources and dollar impact."""

    def __init__(self, *, notifications: NotificationService) -> None:
        self._notifications = notifications

    def send_weekly_digests(
        self,
        db: Session,
        *,
        account: AWSAccount,
        actor_user_id: uuid.UUID | None = None,
        include_unattributed: bool = False,
    ) -> dict[str, Any]:
        rows = list(
            db.scalars(
                select(ResourceAttribution)
                .where(
                    ResourceAttribution.account_id == account.id,
                    ResourceAttribution.waste_monthly_cost_usd > Decimal("0.00"),
                )
                .order_by(ResourceAttribution.waste_monthly_cost_usd.desc())
            )
        )
        open_findings = {
            (f.resource_type, f.region, f.resource_id): f
            for f in db.scalars(
                select(Finding).where(
                    Finding.aws_account_id == account.id,
                    Finding.status == FindingStatus.OPEN,
                )
            )
        }

        grouped: dict[str, list[ResourceAttribution]] = {}
        for r in rows:
            if r.owner == UNATTRIBUTED_OWNER and not include_unattributed:
                continue
            grouped.setdefault(r.owner, []).append(r)

        settings = get_settings()
        action_url = f"{settings.FRONTEND_BASE_URL}/owners"
        owners_notified: list[str] = []
        deliveries_sent = 0
        total_waste_usd = Decimal("0.00")

        for owner_name, owner_rows in sorted(grouped.items()):
            owner_waste = sum((r.waste_monthly_cost_usd for r in owner_rows), Decimal("0.00"))
            weekly_waste = (owner_waste / Decimal("4.33")).quantize(Decimal("0.01"))
            total_waste_usd += owner_waste

            lines = [
                (
                    f"{owner_name}: your resources wasted ${owner_waste:.2f}/mo "
                    f"(~${weekly_waste:.2f}/week) across {len(owner_rows)} resource(s) "
                    f"in account {account.name}:"
                )
            ]
            for r in owner_rows[:10]:
                f = open_findings.get((r.resource_type, r.region, r.resource_id))
                action_hint = f.recommended_action if f else r.resource_type
                lines.append(
                    f"- {r.resource_id} ({r.region}, {r.resource_type}): "
                    f"${r.waste_monthly_cost_usd:.2f}/mo — {action_hint}"
                )
            if len(owner_rows) > 10:
                lines.append(f"...and {len(owner_rows) - 10} more resource(s).")

            sent = self._notifications.notify_org(
                db,
                org_id=account.org_id,
                event_kind="owner_digest",
                subject=f"CostGuard Weekly Digest — {owner_name}: ${owner_waste:.2f}/mo waste",
                text="\n".join(lines),
                action_url=action_url,
                action_label="Review Cost by Owner",
            )
            deliveries_sent += sent
            owners_notified.append(owner_name)

        record_audit_event(
            db,
            org_id=account.org_id,
            actor_user_id=actor_user_id,
            action="attribution.digest_sent",
            target_type="aws_account",
            target_id=str(account.id),
            details={
                "owners_notified": len(owners_notified),
                "deliveries_sent": deliveries_sent,
                "total_waste_usd": float(total_waste_usd),
            },
        )
        db.commit()
        return {
            "account_id": account.id,
            "owners_notified": len(owners_notified),
            "owners": owners_notified,
            "deliveries_sent": deliveries_sent,
            "total_waste_usd": total_waste_usd,
        }
