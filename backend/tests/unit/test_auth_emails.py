from datetime import UTC, datetime
from unittest.mock import MagicMock

from app.core.config import get_settings
from app.services.auth_emails import (
    dispatch_auth_email,
    get_dev_outbox,
    render_login_alert_email,
    render_welcome_verify_email,
)


def test_dev_outbox_disabled_in_production(monkeypatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    get_settings.cache_clear()
    try:
        dispatch_auth_email(
            to_email="prod@costguard.dev",
            subject="Verify",
            text_body="body",
            html_body="<p>body</p>",
            action_url="https://cost-guard-phi.vercel.app/verify-email?token=secret",
        )
        assert get_dev_outbox("prod@costguard.dev") == []
    finally:
        get_settings.cache_clear()


def test_resend_dispatch_sends_http_request(monkeypatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("RESEND_API_KEY", "re_test_123")
    monkeypatch.setenv("EMAIL_FROM", "CostGuard <onboarding@resend.dev>")
    get_settings.cache_clear()

    post_mock = MagicMock()
    post_mock.return_value.status_code = 200
    post_mock.return_value.raise_for_status = MagicMock()
    monkeypatch.setattr("app.services.auth_emails.httpx.post", post_mock)

    try:
        dispatch_auth_email(
            to_email="user@example.com",
            subject="Verify your email",
            text_body="Click link",
            html_body="<p>Click link</p>",
        )
        assert post_mock.call_count == 1
        call_kwargs = post_mock.call_args.kwargs
        assert call_kwargs["json"]["to"] == ["user@example.com"]
        assert call_kwargs["json"]["from"] == "CostGuard <onboarding@resend.dev>"
    finally:
        get_settings.cache_clear()


def test_smtp_dispatch_sends_mime_email(monkeypatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.setenv("SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "alerts@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "app-password-here")
    get_settings.cache_clear()

    smtp_instance = MagicMock()
    smtp_ctx = MagicMock()
    smtp_ctx.__enter__.return_value = smtp_instance
    smtp_factory = MagicMock(return_value=smtp_ctx)
    monkeypatch.setattr("app.services.auth_emails.smtplib.SMTP", smtp_factory)

    try:
        dispatch_auth_email(
            to_email="recipient@example.com",
            subject="Verify",
            text_body="Hello text",
            html_body="<p>Hello html</p>",
        )
        smtp_factory.assert_called_once_with("smtp.gmail.com", 587, timeout=15)
        smtp_instance.starttls.assert_called_once()
        smtp_instance.login.assert_called_once_with("alerts@example.com", "app-password-here")
        smtp_instance.send_message.assert_called_once()
    finally:
        get_settings.cache_clear()


def test_gmail_api_oauth_dispatch_sends_https_messages(monkeypatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.setenv("GMAIL_CLIENT_ID", "cid-123")
    monkeypatch.setenv("GMAIL_CLIENT_SECRET", "csec-456")
    monkeypatch.setenv("GMAIL_REFRESH_TOKEN", "1//refresh-789")
    monkeypatch.setenv("EMAIL_FROM", "CostGuard <owner@gmail.com>")
    get_settings.cache_clear()

    token_resp = MagicMock(status_code=200)
    token_resp.json.return_value = {"access_token": "ya29.test_access"}
    send_resp = MagicMock(status_code=200)
    post_mock = MagicMock(side_effect=[token_resp, send_resp])
    monkeypatch.setattr("app.services.auth_emails.httpx.post", post_mock)

    try:
        dispatch_auth_email(
            to_email="signup@example.com",
            subject="Verify your email",
            text_body="Verify here",
            html_body="<p>Verify here</p>",
        )
        assert post_mock.call_count == 2
        assert "oauth2.googleapis.com/token" in post_mock.call_args_list[0].args[0]
        send_url = post_mock.call_args_list[1].args[0]
        assert "gmail.googleapis.com/gmail/v1/users/me/messages/send" in send_url
        assert "raw" in post_mock.call_args_list[1].kwargs["json"]
    finally:
        get_settings.cache_clear()


def test_cloudora_templates_and_smtp_ssl_embed_logo_and_banner(monkeypatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.delenv("GMAIL_CLIENT_ID", raising=False)
    monkeypatch.delenv("EMAIL_FROM", raising=False)
    monkeypatch.setenv("SMTP_HOST", "smtpout.secureserver.net")
    monkeypatch.setenv("SMTP_PORT", "465")
    monkeypatch.setenv("SMTP_USER", "support@saveyourcred.com")
    monkeypatch.setenv("SMTP_PASSWORD", "test-secret")
    get_settings.cache_clear()

    smtp_instance = MagicMock()
    smtp_ctx = MagicMock()
    smtp_ctx.__enter__.return_value = smtp_instance
    smtp_ssl_factory = MagicMock(return_value=smtp_ctx)
    monkeypatch.setattr("app.services.auth_emails.smtplib.SMTP_SSL", smtp_ssl_factory)

    try:
        subj, text_body, html_body = render_welcome_verify_email(
            full_name="Smit",
            verify_url="https://cost-guard-phi.vercel.app/verify-email?token=abc",
            email="user@example.com",
            organization_name="Acme Corp",
        )
        assert "Cloudora" in subj
        assert "cid:cloudora-logo" in html_body
        assert "cid:cloudora-banner" in html_body
        assert "Acme Corp" in html_body

        login_subj, login_text, login_html = render_login_alert_email(
            full_name="Smit",
            email="user@example.com",
            signed_in_at=datetime(2026, 12, 26, 5, 10, tzinfo=UTC),
            ip_address="203.0.113.10",
            user_agent="Mozilla/5.0",
            dashboard_url="https://cost-guard-phi.vercel.app/dashboard",
            reset_url="https://cost-guard-phi.vercel.app/forgot-password",
        )
        assert "Cloudora" in login_subj
        assert "203.0.113.10" in login_text
        assert "cid:cloudora-logo" in login_html
        assert "cid:cloudora-banner" in login_html

        dispatch_auth_email(
            to_email="user@example.com",
            subject=subj,
            text_body=text_body,
            html_body=html_body,
        )
        assert smtp_ssl_factory.call_count == 1
        assert smtp_ssl_factory.call_args.args[:2] == ("smtpout.secureserver.net", 465)
        smtp_instance.login.assert_called_once_with("support@saveyourcred.com", "test-secret")
        sent_msg = smtp_instance.send_message.call_args.args[0]
        assert sent_msg["From"] == "Cloudora <support@saveyourcred.com>"
        assert sent_msg["To"] == "user@example.com"
        raw_mime = sent_msg.as_string()
        assert "Content-ID: <cloudora-logo>" in raw_mime
        assert "Content-ID: <cloudora-banner>" in raw_mime
    finally:
        get_settings.cache_clear()
