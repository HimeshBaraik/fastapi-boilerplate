import smtplib
from email import policy
from email.parser import BytesParser
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings, get_settings
from app.services import email_service
from app.services.email_service import OutgoingEmail, TemporaryEmailError, send_email
from app.tasks import send_email_task


@pytest.fixture
def email():
    return OutgoingEmail(recipient="reader@example.com", subject="Hello", body="Welcome!")


def test_worker_saves_preview(tmp_path, monkeypatch, email):
    monkeypatch.chdir(tmp_path)
    task = send_email_task.apply(kwargs=email.model_dump(), throw=True)
    assert task.result == "preview_saved"
    path = tmp_path / "mail-preview" / f"{task.id}.eml"
    message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
    assert message["From"] == "no-reply@example.com"
    assert message["To"] == email.recipient
    assert message["Subject"] == email.subject
    assert message.get_content().strip() == email.body


@pytest.fixture
def smtp(monkeypatch):
    settings = get_settings().model_copy(update={
        "EMAIL_BACKEND": "smtp",
        "SMTP_HOST": "smtp.example.com",
        "SMTP_PORT": 587,
        "SMTP_SECURITY": "starttls",
        "SMTP_USERNAME": "demo",
        "SMTP_PASSWORD": SecretStr("test-password"),
    })
    monkeypatch.setattr(email_service, "get_settings", lambda: settings)
    connection = MagicMock()
    monkeypatch.setattr(smtplib, "SMTP", MagicMock(return_value=connection))
    return connection


def test_smtp_uses_tls_before_login_and_delivery(email, smtp):
    assert send_email(email, uuid4()) == "smtp_accepted"
    assert [call[0] for call in smtp.method_calls] == ["starttls", "login", "send_message"]
    smtp.login.assert_called_once_with("demo", "test-password")
    assert smtp.send_message.call_args.args[0]["To"] == email.recipient


def test_task_retries_temporary_failure_then_succeeds(email, smtp):
    smtp.send_message.side_effect = [smtplib.SMTPDataError(451, b"try later"), None]
    job = send_email_task.apply(kwargs=email.model_dump())
    assert job.result == "smtp_accepted"
    assert smtp.send_message.call_count == 2


def test_smtp_retries_explicit_temporary_rejections_only(email, smtp):
    smtp.send_message.side_effect = smtplib.SMTPRecipientsRefused(
        {email.recipient: (450, b"try later")}
    )
    with pytest.raises(TemporaryEmailError):
        send_email(email, uuid4())
    smtp.send_message.side_effect = smtplib.SMTPRecipientsRefused(
        {email.recipient: (550, b"unknown mailbox")}
    )
    with pytest.raises(RuntimeError, match="rejected the recipient"):
        send_email(email, uuid4())
    smtp.send_message.side_effect = smtplib.SMTPServerDisconnected()
    with pytest.raises(smtplib.SMTPServerDisconnected):
        send_email(email, uuid4())


def test_invalid_email_and_unsafe_smtp_config():
    with pytest.raises(ValidationError):
        OutgoingEmail(recipient="reader@example.com", subject="Hello\nBcc: other", body="Hi")
    with pytest.raises(ValidationError, match="Plain SMTP"):
        Settings(
            _env_file=None,
            DATABASE_URL="unused",
            JWT_SECRET_KEY="test",
            EMAIL_BACKEND="smtp",
            SMTP_HOST="smtp.example.com",
            SMTP_SECURITY="plain",
        )
