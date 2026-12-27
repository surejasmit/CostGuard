import base64
import html
import logging
import smtplib
import ssl
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from email.message import EmailMessage
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx
from botocore.config import Config as BotoConfig
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import BackgroundTasks

from app.core.config import Settings, get_settings
from app.services.kms import _build_boto_session

logger = logging.getLogger(__name__)
_PROD_ENVS = {"prod", "production"}
_EMAIL_ASSETS_DIR = Path(__file__).resolve().parents[1] / "assets" / "email"
_INLINE_ASSETS: tuple[tuple[str, str], ...] = (
    ("cloudora-logo", "cloudora-logo.png"),
    ("cloudora-banner", "cloudora-banner.png"),
)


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


@lru_cache(maxsize=8)
def _load_email_asset(filename: str) -> bytes | None:
    path = _EMAIL_ASSETS_DIR / filename
    try:
        return path.read_bytes()
    except OSError:
        return None


def _build_ssl_context() -> ssl.SSLContext:
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _render_details_rows(details: list[tuple[str, str]]) -> str:
    if not details:
        return ""
    rows_html = []
    for idx, (label, value) in enumerate(details):
        border = "border-top:1px solid #262629;" if idx > 0 else ""
        rows_html.append(
            f'<tr>'
            f'<td style="padding:10px 14px;{border}font-size:13px;color:#A3A3A3;width:36%">'
            f"{html.escape(label)}</td>"
            f'<td style="padding:10px 14px;{border}font-size:13px;font-weight:600;'
            f'color:#F5F5F5;text-align:right;word-break:break-word">'
            f"{html.escape(value)}</td>"
            f"</tr>"
        )
    return (
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" '
        'style="margin:18px 0 22px;background-color:#141416;border:1px solid #262629;'
        'border-radius:12px;border-collapse:separate;overflow:hidden">'
        f"{''.join(rows_html)}"
        "</table>"
    )


def _render_cloudora_email_shell(
    *,
    badge: str,
    title: str,
    greeting_name: str,
    intro_html: str,
    cta_label: str,
    cta_url: str,
    details: list[tuple[str, str]] | None = None,
    secondary_note_html: str = "",
    footer_note: str = "",
) -> str:
    safe_name = html.escape(greeting_name.strip() or "there")
    safe_badge = html.escape(badge)
    safe_title = html.escape(title)
    safe_url = html.escape(cta_url)
    safe_cta = html.escape(cta_label)
    details_html = _render_details_rows(details or [])
    safe_footer = html.escape(
        footer_note
        or "Cloudora connects via least-privilege AWS IAM roles and never stores access keys."
    )

    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1.0">'
        f"<title>{safe_title}</title></head>"
        '<body style="margin:0;padding:0;background-color:#050507;'
        'font-family:\'Plus Jakarta Sans\',\'Segoe UI\',Roboto,Helvetica,Arial,sans-serif;">'
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" '
        'style="background-color:#050507;padding:28px 14px">'
        '<tr><td align="center">'
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" '
        'style="max-width:600px;background-color:#0B0B0D;border:1px solid #262629;'
        'border-radius:20px;overflow:hidden;color:#F5F5F5">'
        # Header with Cloudora logo + badge
        '<tr><td style="padding:22px 26px 16px;border-bottom:1px solid #1E1E22">'
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0"><tr>'
        '<td style="vertical-align:middle">'
        '<table role="presentation" cellspacing="0" cellpadding="0"><tr>'
        '<td style="vertical-align:middle;padding-right:10px">'
        '<img src="cid:cloudora-logo" width="36" height="36" alt="Cloudora Logo" '
        'style="display:block;border-radius:9px;border:0;outline:none">'
        "</td>"
        '<td style="vertical-align:middle;font-size:20px;font-weight:800;'
        'letter-spacing:-0.03em;color:#F5F5F5">'
        'Cloud<span style="color:#F59E0B">ora</span>'
        "</td>"
        "</tr></table>"
        "</td>"
        '<td align="right" style="vertical-align:middle">'
        '<span style="display:inline-block;padding:5px 11px;border-radius:9999px;'
        "background-color:#1F140C;border:1px solid #7C2D12;color:#FDBA74;"
        'font-size:11px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase">'
        f"{safe_badge}</span>"
        "</td>"
        "</tr></table>"
        "</td></tr>"
        # Hero Banner Image
        '<tr><td style="padding:18px 26px 4px">'
        '<img src="cid:cloudora-banner" width="548" alt="Cloudora AWS Cost Optimization" '
        'style="display:block;width:100%;max-width:548px;height:auto;border-radius:14px;border:0">'
        "</td></tr>"
        # Body Content
        '<tr><td style="padding:18px 26px 26px;line-height:1.6">'
        f'<h1 style="margin:0 0 12px;font-size:24px;line-height:1.25;color:#FFFFFF;'
        f'font-weight:700">{safe_title}</h1>'
        f'<p style="margin:0 0 12px;font-size:15px;color:#D4D4D8">Hi {safe_name},</p>'
        f'<div style="font-size:15px;color:#A3A3A3">{intro_html}</div>'
        f"{details_html}"
        '<table role="presentation" cellspacing="0" cellpadding="0" style="margin:22px 0 18px">'
        '<tr><td align="center" style="border-radius:9999px;background-color:#EA580C">'
        f'<a href="{safe_url}" style="display:inline-block;padding:13px 26px;'
        "font-size:14px;font-weight:700;color:#FFFFFF;text-decoration:none;"
        f'border-radius:9999px">{safe_cta}</a>'
        "</td></tr></table>"
        f"{secondary_note_html}"
        '<p style="margin:16px 0 0;font-size:12px;color:#71717A;word-break:break-all">'
        f'Button not working? Copy this link into your browser:<br>'
        f'<a href="{safe_url}" style="color:#F59E0B;text-decoration:underline">{safe_url}</a>'
        "</p>"
        "</td></tr>"
        # Footer
        '<tr><td style="padding:16px 26px;background-color:#08080A;'
        'border-top:1px solid #1E1E22;font-size:12px;color:#71717A;line-height:1.5">'
        '<p style="margin:0 0 4px;color:#A1A1AA;font-weight:600">'
        "Cloudora Security &amp; FinOps</p>"
        f'<p style="margin:0">{safe_footer}</p>'
        "</td></tr>"
        "</table>"
        "</td></tr></table></body></html>"
    )


def render_welcome_verify_email(
    *,
    full_name: str,
    verify_url: str,
    email: str | None = None,
    organization_name: str | None = None,
) -> tuple[str, str, str]:
    subject = "Welcome to Cloudora — Verify your email"
    name = full_name.strip() or "there"
    details: list[tuple[str, str]] = []
    if organization_name:
        details.append(("Workspace", organization_name.strip()))
    if email:
        details.append(("Account Email", email.strip().lower()))
    details.append(("Link Expires", "60 minutes"))

    text_body = (
        f"Hi {name},\n\n"
        "Welcome to Cloudora! Verify your email address to activate alerts and finish "
        "setting up your AWS cost optimization workspace:\n"
        f"{verify_url}\n\n"
        "This link expires in 60 minutes. Cloudora connects via a read-only AWS IAM role "
        "by default and never stores access keys.\n"
    )
    html_body = _render_cloudora_email_shell(
        badge="Account Created",
        title="Welcome to Cloudora",
        greeting_name=name,
        intro_html=(
            "<p style=\"margin:0 0 10px\">Your Cloudora workspace is ready. Confirm your email "
            "address below to activate security notifications and verify account ownership.</p>"
        ),
        cta_label="Verify Email Address",
        cta_url=verify_url,
        details=details,
        secondary_note_html=(
            '<p style="margin:0;font-size:13px;color:#A3A3A3">'
            "If you did not create a Cloudora account, you can safely ignore this email.</p>"
        ),
    )
    return subject, text_body, html_body


def render_login_alert_email(
    *,
    full_name: str,
    email: str,
    signed_in_at: datetime,
    ip_address: str | None,
    user_agent: str | None,
    dashboard_url: str,
    reset_url: str,
) -> tuple[str, str, str]:
    name = full_name.strip() or "there"
    ts_str = signed_in_at.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    ip_display = (ip_address or "").strip() or "Unknown"
    ua_raw = (user_agent or "").strip()
    ua_display = (ua_raw[:84] + "...") if len(ua_raw) > 84 else (ua_raw or "Web browser")

    subject = "New sign-in to your Cloudora account"
    text_body = (
        f"Hi {name},\n\n"
        f"We noticed a new sign-in to your Cloudora account ({email}).\n\n"
        f"Time: {ts_str}\n"
        f"IP Address: {ip_display}\n"
        f"Device / Browser: {ua_display}\n\n"
        f"Open Dashboard: {dashboard_url}\n"
        f"If this wasn't you, reset your password immediately: {reset_url}\n"
    )
    safe_reset_url = html.escape(reset_url)
    html_body = _render_cloudora_email_shell(
        badge="Sign-In Alert",
        title="New sign-in to your account",
        greeting_name=name,
        intro_html=(
            "<p style=\"margin:0 0 10px\">We detected a successful sign-in to your Cloudora "
            "workspace. If this was you, no action is needed.</p>"
        ),
        cta_label="Open Cloudora Dashboard",
        cta_url=dashboard_url,
        details=[
            ("Account Email", email),
            ("Signed In At", ts_str),
            ("IP Address", ip_display),
            ("Device / Browser", ua_display),
        ],
        secondary_note_html=(
            '<p style="margin:0;font-size:13px;color:#FCA5A5">'
            "Didn't recognize this activity? "
            f'<a href="{safe_reset_url}" style="color:#F87171;font-weight:700;'
            'text-decoration:underline">Reset your password immediately</a>.</p>'
        ),
    )
    return subject, text_body, html_body


def render_password_reset_email(*, full_name: str, reset_url: str) -> tuple[str, str, str]:
    name = full_name.strip() or "there"
    subject = "Reset your Cloudora password"
    text_body = (
        f"Hi {name},\n\n"
        "We received a request to reset your Cloudora password. Choose a new password here:\n"
        f"{reset_url}\n\n"
        "This link expires in 60 minutes and can only be used once. "
        "If you did not request a reset, no changes have been made.\n"
    )
    html_body = _render_cloudora_email_shell(
        badge="Security",
        title="Password reset request",
        greeting_name=name,
        intro_html=(
            "<p style=\"margin:0 0 10px\">Use the single-use button below to choose a new "
            "password for your Cloudora account.</p>"
        ),
        cta_label="Reset Password",
        cta_url=reset_url,
        details=[("Link Expires", "60 minutes (single-use)")],
        secondary_note_html=(
            '<p style="margin:0;font-size:13px;color:#A3A3A3">'
            "All active sessions will be signed out once your password is updated.</p>"
        ),
    )
    return subject, text_body, html_body


def render_billing_support_email(
    *,
    ticket_id: str,
    user_name: str,
    user_email: str,
    org_name: str,
    org_id: str,
    category: str,
    issue_subject: str,
    issue_message: str,
    plan_label: str,
    subscription_status: str,
    razorpay_subscription_id: str | None = None,
    razorpay_payment_id: str | None = None,
) -> tuple[str, str, str]:
    subject = f"[Cloudora Billing Support #{ticket_id[:8]}] {issue_subject.strip()}"
    safe_msg = html.escape(issue_message.strip()).replace("\n", "<br>")
    details: list[tuple[str, str]] = [
        ("Ticket ID", ticket_id),
        ("Customer", f"{user_name} ({user_email})"),
        ("Organization", f"{org_name} ({org_id})"),
        ("Category", category.replace("_", " ").title()),
        ("Current Plan", f"{plan_label} ({subscription_status})"),
    ]
    if razorpay_subscription_id:
        details.append(("Subscription ID", razorpay_subscription_id))
    if razorpay_payment_id:
        details.append(("Payment ID", razorpay_payment_id))

    text_body = (
        f"Cloudora Billing Support Query\n\n"
        f"Ticket ID: {ticket_id}\n"
        f"Customer: {user_name} <{user_email}>\n"
        f"Organization: {org_name} ({org_id})\n"
        f"Category: {category}\n"
        f"Plan / Status: {plan_label} / {subscription_status}\n"
        f"Subscription ID: {razorpay_subscription_id or '-'}\n"
        f"Payment ID: {razorpay_payment_id or '-'}\n\n"
        f"Subject: {issue_subject.strip()}\n"
        f"Issue Details:\n{issue_message.strip()}\n"
    )
    html_body = _render_cloudora_email_shell(
        badge="Billing Support",
        title=f"Payment query: {issue_subject.strip()}",
        greeting_name="Support Team",
        intro_html=(
            '<p style="margin:0 0 12px">A user submitted a payment or subscription support query '
            "from Cloudora Billing.</p>"
            f'<div style="padding:14px;border-radius:10px;background-color:#141416;'
            f'border:1px solid #262629;color:#F5F5F5;font-size:14px">{safe_msg}</div>'
        ),
        cta_label=f"Reply to {user_email}",
        cta_url=f"mailto:{user_email}?subject={html.escape(f'Re: {subject}')}",
        details=details,
        secondary_note_html=(
            '<p style="margin:0;font-size:13px;color:#A3A3A3">'
            "Replying to this email will address the customer's registered email directly.</p>"
        ),
    )
    return subject, text_body, html_body


def _resolve_sender(settings: Settings) -> str:
    if settings.EMAIL_FROM and settings.EMAIL_FROM.strip():
        return settings.EMAIL_FROM.strip()
    if settings.SMTP_USER and "@" in settings.SMTP_USER:
        return f"Cloudora <{settings.SMTP_USER.strip()}>"
    return settings.SES_SENDER_EMAIL


def _build_mime_message(
    *,
    sender: str,
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str,
    reply_to: str | None = None,
) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to_email
    msg["Subject"] = subject
    if reply_to and reply_to.strip():
        msg["Reply-To"] = reply_to.strip()
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    payload = msg.get_payload()
    if isinstance(payload, list) and len(payload) >= 2:
        html_part = payload[1]
        for cid, filename in _INLINE_ASSETS:
            if f"cid:{cid}" in html_body:
                asset_bytes = _load_email_asset(filename)
                if asset_bytes:
                    html_part.add_related(
                        asset_bytes,
                        maintype="image",
                        subtype="png",
                        cid=f"<{cid}>",
                        filename=filename,
                    )
    return msg


def _send_via_resend(
    *,
    api_key: str,
    sender: str,
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str,
    reply_to: str | None = None,
) -> None:
    payload: dict[str, Any] = {
        "from": sender,
        "to": [to_email],
        "subject": subject,
        "text": text_body,
        "html": html_body,
    }
    if reply_to and reply_to.strip():
        payload["reply_to"] = reply_to.strip()

    attachments: list[dict[str, str]] = []
    for cid, filename in _INLINE_ASSETS:
        if f"cid:{cid}" in html_body:
            asset_bytes = _load_email_asset(filename)
            if asset_bytes:
                attachments.append(
                    {
                        "filename": filename,
                        "content": base64.b64encode(asset_bytes).decode("ascii"),
                        "content_id": cid,
                    }
                )
    if attachments:
        payload["attachments"] = attachments

    resp = httpx.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {api_key}"},
        json=payload,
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
    reply_to: str | None = None,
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

    msg = _build_mime_message(
        sender=sender,
        to_email=to_email,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
        reply_to=reply_to,
    )
    raw_msg = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")

    send_resp = httpx.post(
        "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"raw": raw_msg},
        timeout=8.0,
    )
    if send_resp.status_code >= 400:
        logger.warning(
            "Gmail API send rejected (%s) to %s: %s",
            send_resp.status_code,
            to_email,
            send_resp.text,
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
    reply_to: str | None = None,
) -> None:
    msg = _build_mime_message(
        sender=sender,
        to_email=to_email,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
        reply_to=reply_to,
    )

    tls_ctx = _build_ssl_context()
    if settings.SMTP_PORT == 465:
        with smtplib.SMTP_SSL(
            settings.SMTP_HOST or "", settings.SMTP_PORT, context=tls_ctx, timeout=15
        ) as srv:
            srv.login(settings.SMTP_USER or "", settings.SMTP_PASSWORD or "")
            srv.send_message(msg)
    else:
        with smtplib.SMTP(settings.SMTP_HOST or "", settings.SMTP_PORT, timeout=15) as srv:
            if settings.SMTP_USE_TLS:
                srv.starttls(context=tls_ctx)
            srv.login(settings.SMTP_USER or "", settings.SMTP_PASSWORD or "")
            srv.send_message(msg)
    logger.info("Auth email delivered via SMTP to %s", to_email)


def _send_auth_email_sync(
    *,
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str,
    reply_to: str | None = None,
) -> bool:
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
                reply_to=reply_to,
            )
            return True

        if settings.RESEND_API_KEY:
            _send_via_resend(
                api_key=settings.RESEND_API_KEY.strip(),
                sender=sender,
                to_email=to_email,
                subject=subject,
                text_body=text_body,
                html_body=html_body,
                reply_to=reply_to,
            )
            return True

        if settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD:
            _send_via_smtp(
                settings=settings,
                sender=sender,
                to_email=to_email,
                subject=subject,
                text_body=text_body,
                html_body=html_body,
                reply_to=reply_to,
            )
            return True

        kwargs: dict[str, Any] = {
            "region_name": settings.AWS_REGION,
            "config": BotoConfig(connect_timeout=3, read_timeout=5, retries={"max_attempts": 1}),
        }
        if settings.AWS_ENDPOINT_URL:
            kwargs["endpoint_url"] = settings.AWS_ENDPOINT_URL
        ses = _build_boto_session().client("ses", **kwargs)
        ses_kwargs: dict[str, Any] = {
            "Source": sender,
            "Destination": {"ToAddresses": [to_email]},
            "Message": {
                "Subject": {"Data": subject, "Charset": "UTF-8"},
                "Body": {
                    "Text": {"Data": text_body, "Charset": "UTF-8"},
                    "Html": {"Data": html_body, "Charset": "UTF-8"},
                },
            },
        }
        if reply_to and reply_to.strip():
            ses_kwargs["ReplyToAddresses"] = [reply_to.strip()]
        ses.send_email(**ses_kwargs)
        logger.info("Auth email delivered via AWS SES to %s", to_email)
        return True
    except (ClientError, BotoCoreError, httpx.HTTPError, smtplib.SMTPException, OSError) as exc:
        logger.warning("Auth email delivery failed for %s: %s", to_email, exc)
        return False


def send_billing_support_email(
    *,
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str,
    reply_to: str,
) -> str:
    """Deliver a billing support query to support@saveyourcred.com and report status."""
    settings = get_settings()
    normalized = to_email.lower().strip()
    if settings.ENVIRONMENT.lower() not in _PROD_ENVS:
        _DEV_OUTBOX.append(
            {
                "to_email": normalized,
                "subject": subject,
                "text_body": text_body,
                "action_url": None,
            }
        )

    if settings.ENVIRONMENT == "test":
        return "skipped"

    has_direct_provider = bool(
        (settings.GMAIL_CLIENT_ID and settings.GMAIL_CLIENT_SECRET and settings.GMAIL_REFRESH_TOKEN)
        or settings.RESEND_API_KEY
        or (settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD)
    )
    if not settings.NOTIFICATIONS_ENABLED and not has_direct_provider:
        return "skipped"

    delivered = _send_auth_email_sync(
        to_email=normalized,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
        reply_to=reply_to,
    )
    return "sent" if delivered else "failed"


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
