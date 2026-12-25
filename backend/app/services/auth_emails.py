import base64
import html
import logging
import smtplib
import ssl
from collections import deque
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Any

import httpx
from botocore.config import Config as BotoConfig
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import BackgroundTasks

from app.core.config import Settings, get_settings
from app.services.kms import _build_boto_session

logger = logging.getLogger(__name__)
_PROD_ENVS = {"prod", "production"}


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
    if settings.ENVIRONMENT.lower() in _PROD_ENVS:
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


def _resolve_sender(settings: Settings) -> str:
    if settings.EMAIL_FROM and settings.EMAIL_FROM.strip():
        return settings.EMAIL_FROM.strip()
    if settings.SMTP_USER and "@" in settings.SMTP_USER:
        return settings.SMTP_USER.strip()
    return settings.SES_SENDER_EMAIL


def _send_via_resend(
    *, api_key: str, sender: str, to_email: str, subject: str, text_body: str, html_body: str
) -> None:
    resp = httpx.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "from": sender,
            "to": [to_email],
            "subject": subject,
            "text": text_body,
            "html": html_body,
        },
        timeout=8.0,
    )
    if resp.status_code >= 400:
        logger.warning(
            "Resend rejected auth email (%s) to %s: %s", resp.status_code, to_email, resp.text
        )
    resp.raise_for_status()
    logger.info("Auth email delivered via Resend to %s", to_email)


def _send_via_gmail_api(
    *,
    settings: Settings,
    sender: str,
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str,
) -> None:
    token_resp = httpx.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": (settings.GMAIL_CLIENT_ID or "").strip(),
            "client_secret": (settings.GMAIL_CLIENT_SECRET or "").strip(),
            "refresh_token": (settings.GMAIL_REFRESH_TOKEN or "").strip(),
            "grant_type": "refresh_token",
        },
        timeout=8.0,
    )
    if token_resp.status_code >= 400:
        logger.warning(
            "Gmail OAuth token refresh failed (%s): %s", token_resp.status_code, token_resp.text
        )
    token_resp.raise_for_status()
    access_token = token_resp.json()["access_token"]

    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    raw_msg = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")

    send_resp = httpx.post(
        "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"raw": raw_msg},
        timeout=8.0,
    )
    if send_resp.status_code >= 400:
        logger.warning(
            "Gmail API send rejected (%s) to %s: %s", send_resp.status_code, to_email, send_resp.text
        )
    send_resp.raise_for_status()
    logger.info("Auth email delivered via Gmail API to %s", to_email)


def _send_via_smtp(
    *,
    settings: Settings,
    sender: str,
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str,
) -> None:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    tls_ctx = ssl.create_default_context()
    if settings.SMTP_PORT == 465:
        with smtplib.SMTP_SSL(
            settings.SMTP_HOST or "", settings.SMTP_PORT, context=tls_ctx, timeout=8
        ) as srv:
            srv.login(settings.SMTP_USER or "", settings.SMTP_PASSWORD or "")
            srv.send_message(msg)
    else:
        with smtplib.SMTP(settings.SMTP_HOST or "", settings.SMTP_PORT, timeout=8) as srv:
            if settings.SMTP_USE_TLS:
                srv.starttls(context=tls_ctx)
            srv.login(settings.SMTP_USER or "", settings.SMTP_PASSWORD or "")
            srv.send_message(msg)
    logger.info("Auth email delivered via SMTP to %s", to_email)


def _send_auth_email_sync(
    *, to_email: str, subject: str, text_body: str, html_body: str
) -> None:
    settings = get_settings()
    sender = _resolve_sender(settings)

    try:
        if (
            settings.GMAIL_CLIENT_ID
            and settings.GMAIL_CLIENT_SECRET
            and settings.GMAIL_REFRESH_TOKEN
        ):
            _send_via_gmail_api(
                settings=settings,
                sender=sender,
                to_email=to_email,
                subject=subject,
                text_body=text_body,
                html_body=html_body,
            )
            return

        if settings.RESEND_API_KEY:
            _send_via_resend(
                api_key=settings.RESEND_API_KEY.strip(),
                sender=sender,
                to_email=to_email,
                subject=subject,
                text_body=text_body,
                html_body=html_body,
            )
            return

        if settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD:
            _send_via_smtp(
                settings=settings,
                sender=sender,
                to_email=to_email,
                subject=subject,
                text_body=text_body,
                html_body=html_body,
            )
            return

        kwargs: dict[str, Any] = {
            "region_name": settings.AWS_REGION,
            "config": BotoConfig(connect_timeout=3, read_timeout=5, retries={"max_attempts": 1}),
        }
        if settings.AWS_ENDPOINT_URL:
            kwargs["endpoint_url"] = settings.AWS_ENDPOINT_URL
        ses = _build_boto_session().client("ses", **kwargs)
        ses.send_email(
            Source=sender,
            Destination={"ToAddresses": [to_email]},
            Message={
                "Subject": {"Data": subject, "Charset": "UTF-8"},
                "Body": {
                    "Text": {"Data": text_body, "Charset": "UTF-8"},
                    "Html": {"Data": html_body, "Charset": "UTF-8"},
                },
            },
        )
        logger.info("Auth email delivered via AWS SES to %s", to_email)
    except (ClientError, BotoCoreError, httpx.HTTPError, smtplib.SMTPException, OSError) as exc:
        logger.warning("Auth email delivery failed for %s: %s", to_email, exc)


def dispatch_auth_email(
    *,
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str,
    action_url: str | None = None,
    background_tasks: BackgroundTasks | None = None,
) -> None:
    """Record non-prod outbox previews synchronously and offload email send off-request."""
    settings = get_settings()
    normalized = to_email.lower().strip()
    if settings.ENVIRONMENT.lower() not in _PROD_ENVS:
        _DEV_OUTBOX.append(
            {
                "to_email": normalized,
                "subject": subject,
                "text_body": text_body,
                "action_url": action_url,
            }
        )

    if settings.ENVIRONMENT == "test":
        return

    has_direct_provider = bool(
        (settings.GMAIL_CLIENT_ID and settings.GMAIL_CLIENT_SECRET and settings.GMAIL_REFRESH_TOKEN)
        or settings.RESEND_API_KEY
        or (settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD)
    )
    if not settings.NOTIFICATIONS_ENABLED and not has_direct_provider:
        logger.info("Auth email skipped (notifications disabled and no Resend/SMTP configured)")
        return

    if background_tasks is not None:
        background_tasks.add_task(
            _send_auth_email_sync,
            to_email=normalized,
            subject=subject,
            text_body=text_body,
            html_body=html_body,
        )
    else:
        _send_auth_email_sync(
            to_email=normalized,
            subject=subject,
            text_body=text_body,
            html_body=html_body,
        )
