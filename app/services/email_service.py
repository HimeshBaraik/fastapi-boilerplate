"""Build a message and either save it locally or submit it to SMTP."""

import smtplib
import ssl
from email import policy
from email.message import EmailMessage
from email.utils import formatdate
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.core.config import Settings, get_settings


class OutgoingEmail(BaseModel):
    recipient: EmailStr
    subject: str = Field(min_length=1, max_length=200, pattern=r"^[^\r\n]+$")
    body: str = Field(min_length=1)


class TemporaryEmailError(Exception):
    """The server explicitly rejected this attempt with a temporary error."""


def _submit_smtp(message: EmailMessage, settings: Settings) -> None:
    host, port = settings.SMTP_HOST, settings.SMTP_PORT
    context = ssl.create_default_context()
    if settings.SMTP_SECURITY == "ssl":
        client = smtplib.SMTP_SSL(host, port, timeout=10, context=context)
    else:
        client = smtplib.SMTP(host, port, timeout=10)

    with client:
        if settings.SMTP_SECURITY == "starttls":
            client.starttls(context=context)
        if settings.SMTP_USERNAME:
            client.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD.get_secret_value())
        client.send_message(message)


def send_email(email: OutgoingEmail, task_id: UUID) -> str:
    settings = get_settings()
    message = EmailMessage(policy=policy.SMTP)
    message["From"] = settings.EMAIL_FROM
    message["To"] = email.recipient
    message["Subject"] = email.subject
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = f"<{task_id}@{settings.EMAIL_FROM.split('@')[-1]}>"
    message.set_content(email.body)

    if settings.EMAIL_BACKEND == "preview":
        directory = Path("mail-preview")
        directory.mkdir(exist_ok=True)
        (directory / f"{task_id}.eml").write_bytes(message.as_bytes())
        return "preview_saved"

    try:
        _submit_smtp(message, settings)
    except smtplib.SMTPRecipientsRefused as exc:
        code, _ = exc.recipients[email.recipient]
        if 400 <= code < 500:
            raise TemporaryEmailError("Temporary recipient rejection") from None
        raise RuntimeError("SMTP rejected the recipient") from None
    # Only retry rejections before or during submission. A disconnect or a
    # failed QUIT after acceptance must not trigger a duplicate email.
    except (
        smtplib.SMTPConnectError,
        smtplib.SMTPAuthenticationError,
        smtplib.SMTPSenderRefused,
        smtplib.SMTPDataError,
    ) as exc:
        if 400 <= exc.smtp_code < 500:
            raise TemporaryEmailError("Temporary SMTP rejection") from None
        raise RuntimeError("SMTP rejected the message") from None
    return "smtp_accepted"
