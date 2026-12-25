import logging
import uuid
from typing import Any

import httpx
from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.notification_channel import NotificationChannel, NotificationChannelType
from app.services.audit import record_audit_event
from app.services.entitlements import Feature, has_feature
from app.services.kms import KmsEncryptionService, _build_boto_session

logger = logging.getLogger(__name__)


def mask_target(channel_type: NotificationChannelType, target: str) -> str:
    if channel_type == NotificationChannelType.EMAIL:
        return target.strip()
    if len(target) <= 28:
        return "https://hooks.slack.com/***"
    return f"{target[:28]}...{target[-6:]}"


class NotificationService:
    """Delivers Slack webhook and AWS SES email alerts for CostGuard events."""

    def __init__(
        self,
        kms: KmsEncryptionService,
        ses_client: Any | None = None,
        http_post: Any | None = None,
    ) -> None:
        self._kms = kms
        self._ses = ses_client
        self._http_post = http_post or httpx.post

    def _get_ses(self) -> Any:
        if self._ses is None:
            settings = get_settings()
            kwargs: dict[str, Any] = {"region_name": settings.AWS_REGION}
            if settings.AWS_ENDPOINT_URL:
                kwargs["endpoint_url"] = settings.AWS_ENDPOINT_URL
            self._ses = _build_boto_session().client("ses", **kwargs)
        return self._ses

    def _context(self, org_id: uuid.UUID, channel_id: uuid.UUID) -> dict[str, str]:
        return {"org_id": str(org_id), "channel_id": str(channel_id)}

    def encrypt_target(self, org_id: uuid.UUID, channel_id: uuid.UUID, target: str) -> str:
        return self._kms.encrypt(target.strip(), context=self._context(org_id, channel_id))

    def decrypt_target(self, channel: NotificationChannel) -> str:
        return self._kms.decrypt(
            channel.target_encrypted, context=self._context(channel.org_id, channel.id)
        )

    def send_to_channel(
        self,
        channel: NotificationChannel,
        *,
        subject: str,
        text: str,
        action_url: str | None = None,
        action_label: str | None = None,
    ) -> None:
        target = self.decrypt_target(channel)
        if channel.channel_type == NotificationChannelType.SLACK:
            blocks: list[dict[str, Any]] = [
                {
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": f"*{subject}*\n{text}"},
                }
            ]
            if action_url and action_label:
                blocks.append(
                    {
                        "type": "actions",
                        "elements": [
                            {
                                "type": "button",
                                "text": {"type": "plain_text", "text": action_label},
                                "url": action_url,
                                "style": "primary",
                            }
                        ],
                    }
                )
            resp = self._http_post(
                target,
                json={"text": f"{subject}: {text}", "blocks": blocks},
                timeout=5.0,
            )
            resp.raise_for_status()
            return

        # Email via AWS SES
        settings = get_settings()
        body_html = (
            "<div style=\"margin:0;padding:24px;background-color:#000000;"
            "font-family:'Plus Jakarta Sans',system-ui,-apple-system,sans-serif;\">"
            "<div style=\"max-width:560px;margin:0 auto;background-color:#0A0A0A;"
            "border:1px solid #2E2E30;border-radius:22px;padding:28px;color:#F5F5F5;\">"
            "<p style=\"margin:0 0 8px 0;font-size:12px;font-weight:700;letter-spacing:0.12em;"
            "text-transform:uppercase;color:#51F0A8;\">CostGuard Alert</p>"
            f'<h3 style="margin:0 0 12px 0;font-size:20px;line-height:1.3;'
            f'color:#F5F5F5;">{subject}</h3>'
            f'<p style="margin:0;font-size:14px;line-height:1.6;'
            f"color:#A3A3A3;\">{text.replace(chr(10), '<br/>')}</p>"
        )
        body_text = f"{subject}\n\n{text}"
        if action_url and action_label:
            body_html += (
                f'<p style="margin:22px 0 0 0;"><a href="{action_url}" '
                'style="display:inline-block;background-color:#51F0A8;color:#041B11;'
                'padding:11px 22px;border-radius:9999px;text-decoration:none;'
                f'font-weight:700;font-size:14px;">{action_label}</a></p>'
            )
            body_text += f"\n\n{action_label}: {action_url}"
        body_html += "</div></div>"

        self._get_ses().send_email(
            Source=settings.SES_SENDER_EMAIL,
            Destination={"ToAddresses": [target]},
            Message={
                "Subject": {"Data": subject, "Charset": "UTF-8"},
                "Body": {
                    "Text": {"Data": body_text, "Charset": "UTF-8"},
                    "Html": {"Data": body_html, "Charset": "UTF-8"},
                },
            },
        )

    def notify_org(
        self,
        db: Session,
        *,
        org_id: uuid.UUID,
        event_kind: str,
        subject: str,
        text: str,
        action_url: str | None = None,
        action_label: str | None = None,
    ) -> int:
        settings = get_settings()
        if not settings.NOTIFICATIONS_ENABLED:
            return 0

        channels = list(
            db.scalars(
                select(NotificationChannel).where(
                    NotificationChannel.org_id == org_id,
                    NotificationChannel.enabled.is_(True),
                )
            )
        )
        allow_slack = has_feature(db, org_id, Feature.SLACK_ALERTS)
        sent = 0
        for ch in channels:
            if ch.channel_type == NotificationChannelType.SLACK and not allow_slack:
                continue
            if not self._matches_subscription(ch, event_kind):
                continue
            try:
                self.send_to_channel(
                    ch,
                    subject=subject,
                    text=text,
                    action_url=action_url,
                    action_label=action_label,
                )
                sent += 1
                record_audit_event(
                    db,
                    org_id=org_id,
                    actor_user_id=None,
                    action="notification.sent",
                    target_type="notification_channel",
                    target_id=str(ch.id),
                    details={"event_kind": event_kind, "channel_type": ch.channel_type.value},
                )
            except (httpx.HTTPError, ClientError, BotoCoreError, Exception) as exc:
                logger.warning("Notification delivery failed for %s: %s", ch.id, type(exc).__name__)
                record_audit_event(
                    db,
                    org_id=org_id,
                    actor_user_id=None,
                    action="notification.failed",
                    target_type="notification_channel",
                    target_id=str(ch.id),
                    status="failed",
                    details={"event_kind": event_kind, "error": type(exc).__name__},
                )
        return sent

    @staticmethod
    def _matches_subscription(ch: NotificationChannel, event_kind: str) -> bool:
        mapping = {
            "scan_summary": ch.notify_on_scan_summary,
            "approval_request": ch.notify_on_approval_request,
            "action_result": ch.notify_on_action_result,
            "failure": ch.notify_on_failure,
            "owner_digest": ch.notify_on_scan_summary,
            "owner_pre_action": ch.notify_on_action_result,
        }
        return mapping.get(event_kind, True)
