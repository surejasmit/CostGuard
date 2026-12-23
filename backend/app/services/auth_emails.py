import html
import logging
from collections import deque
from dataclasses import dataclass
from typing import Any

from botocore.config import Config as BotoConfig
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import BackgroundTasks

from app.core.config import get_settings
from app.services.kms import _build_boto_session

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RenderedEmail:
    to_email: str
    subject: str
    text_body: str
    html_body: str
    action_url: str | None = None


_DEV_OUTBOX: deque[dict[str, Any]] = deque(maxlen=50)


def get_dev_outbox(email: str | None = None) -> list[dict[str, Any]]:
    settings = get_settings()
    if settings.ENVIRONMENT == "prod":
        return []
    items = list(_DEV_OUTBOX)
    if email:
        target = email.lower().strip()
        items = [i for i in items if i["to_email"] == target]
    return list(reversed(items))


def render_welcome_verify_email(*, full_name: str, verify_url: str) -> tuple[str, str, str]:
    safe_name = html.escape(full_name.strip() or "there")
    safe_url = html.escape(verify_url)
    subject = "Verify your email for CostGuard"
    text_body = (
        f"Hi {full_name.strip() or 'there'},\n\n"
        "Welcome to CostGuard. Verify your email address to complete workspace setup:\n"
        f"{verify_url}\n\n"
        "This link expires in 60 minutes. CostGuard connects via a read-only AWS IAM role "
        "by default and never stores access keys.\n"
    )
    html_body = (
        '<div style="margin:0;padding:24px;background-color:#000000;'
        "font-family:'Plus Jakarta Sans',system-ui,-apple-system,sans-serif;\">"
        '<div style="max-width:560px;margin:0 auto;background-color:#0A0A0A;'
        'border:1px solid #2E2E30;border-radius:22px;padding:28px;color:#F5F5F5;line-height:1.6">'
        '<p style="margin:0 0 8px;font-size:12px;font-weight:700;letter-spacing:0.12em;'
        'text-transform:uppercase;color:#51F0A8">CostGuard</p>'
        '<h2 style="margin:0 0 12px;color:#F5F5F5">Welcome to CostGuard</h2>'
        f'<p style="color:#A3A3A3">Hi {safe_name},</p>'
        '<p style="color:#A3A3A3">Confirm your email address to activate security '
        "notifications and finish setup:</p>"
        f'<p style="margin:24px 0"><a href="{safe_url}" style="display:inline-block;'
        "background-color:#51F0A8;color:#041B11;"
        'padding:12px 24px;border-radius:9999px;text-decoration:none;font-weight:700">'
        "Verify Email</a></p>"
        '<p style="font-size:13px;color:#A3A3A3;margin:0">'
        "This link expires in 60 minutes. If you did not create a CostGuard account, "
        "ignore this email.</p>"
        "</div></div>"
    )
    return subject, text_body, html_body


def render_password_reset_email(*, full_name: str, reset_url: str) -> tuple[str, str, str]:
    safe_name = html.escape(full_name.strip() or "there")
    safe_url = html.escape(reset_url)
    subject = "Reset your CostGuard password"
    text_body = (
        f"Hi {full_name.strip() or 'there'},\n\n"
        "We received a request to reset your CostGuard password. Choose a new password here:\n"
        f"{reset_url}\n\n"
        "This link expires in 60 minutes and can only be used once. "
        "If you did not request a reset, no changes have been made.\n"
    )
    html_body = (
        '<div style="margin:0;padding:24px;background-color:#000000;'
        "font-family:'Plus Jakarta Sans',system-ui,-apple-system,sans-serif;\">"
        '<div style="max-width:560px;margin:0 auto;background-color:#0A0A0A;'
        'border:1px solid #2E2E30;border-radius:22px;padding:28px;color:#F5F5F5;line-height:1.6">'
        '<p style="margin:0 0 8px;font-size:12px;font-weight:700;letter-spacing:0.12em;'
        'text-transform:uppercase;color:#51F0A8">CostGuard Security</p>'
        '<h2 style="margin:0 0 12px;color:#F5F5F5">Password reset request</h2>'
        f'<p style="color:#A3A3A3">Hi {safe_name},</p>'
        '<p style="color:#A3A3A3">Use the single-use link below to set a new '
        "CostGuard password:</p>"
        f'<p style="margin:24px 0"><a href="{safe_url}" style="display:inline-block;'
        "background-color:#51F0A8;color:#041B11;"
        'padding:12px 24px;border-radius:9999px;text-decoration:none;font-weight:700">'
        "Reset Password</a></p>"
        '<p style="font-size:13px;color:#A3A3A3;margin:0">'
        "Expires in 60 minutes. Your existing sessions will be signed out after reset.</p>"
        "</div></div>"
    )
    return subject, text_body, html_body


def _send_ses_email_sync(*, to_email: str, subject: str, text_body: str, html_body: str) -> None:
    settings = get_settings()
    try:
        kwargs: dict[str, Any] = {
            "region_name": settings.AWS_REGION,
            "config": BotoConfig(connect_timeout=3, read_timeout=5, retries={"max_attempts": 1}),
        }
        if settings.AWS_ENDPOINT_URL:
            kwargs["endpoint_url"] = settings.AWS_ENDPOINT_URL
        ses = _build_boto_session().client("ses", **kwargs)
        ses.send_email(
            Source=settings.SES_SENDER_EMAIL,
            Destination={"ToAddresses": [to_email]},
            Message={
                "Subject": {"Data": subject, "Charset": "UTF-8"},
                "Body": {
                    "Text": {"Data": text_body, "Charset": "UTF-8"},
                    "Html": {"Data": html_body, "Charset": "UTF-8"},
                },
            },
        )
    except (ClientError, BotoCoreError, Exception):
        # Never crash onboarding or leak token contents on SES sandbox restrictions in dev
        logger.info("Auth email delivery skipped or unavailable for SES sandbox environment")


def dispatch_auth_email(
    *,
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str,
    action_url: str | None = None,
    background_tasks: BackgroundTasks | None = None,
) -> None:
    """Record non-prod outbox previews synchronously and offload SES send off-request."""
    settings = get_settings()
    normalized = to_email.lower().strip()
    if settings.ENVIRONMENT != "prod":
        _DEV_OUTBOX.append(
            {
                "to_email": normalized,
                "subject": subject,
                "text_body": text_body,
                "action_url": action_url,
            }
        )

    if not settings.NOTIFICATIONS_ENABLED or settings.ENVIRONMENT == "test":
        return

    if background_tasks is not None:
        background_tasks.add_task(
            _send_ses_email_sync,
            to_email=normalized,
            subject=subject,
            text_body=text_body,
            html_body=html_body,
        )
    else:
        _send_ses_email_sync(
            to_email=normalized,
            subject=subject,
            text_body=text_body,
            html_body=html_body,
        )
