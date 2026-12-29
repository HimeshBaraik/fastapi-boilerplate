"""Functions registered with the Celery worker."""

from uuid import UUID

from app.core.celery_app import celery_app
from app.services.email_service import OutgoingEmail, TemporaryEmailError, send_email


@celery_app.task
def ping_worker() -> str:
    return "pong"


@celery_app.task(
    bind=True,
    autoretry_for=(TemporaryEmailError,),
    retry_backoff=5,
    retry_jitter=False,
    max_retries=3,
)
def send_email_task(self, recipient: str, subject: str, body: str) -> str:
    email = OutgoingEmail(recipient=recipient, subject=subject, body=body)
    return send_email(email, UUID(self.request.id))
