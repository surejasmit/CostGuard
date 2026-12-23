from unittest.mock import MagicMock

from app.core.config import get_settings
from app.services.auth_emails import dispatch_auth_email, get_dev_outbox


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
        smtp_factory.assert_called_once_with("smtp.gmail.com", 587, timeout=8)
        smtp_instance.starttls.assert_called_once()
        smtp_instance.login.assert_called_once_with("alerts@example.com", "app-password-here")
        smtp_instance.send_message.assert_called_once()
    finally:
        get_settings.cache_clear()
