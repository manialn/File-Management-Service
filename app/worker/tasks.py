import smtplib

from app.worker.celery_app import celery_app
from app.core.config import settings
from app.services.email_service import send_email


@celery_app.task(
    autoretry_for=(smtplib.SMTPException, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": settings.CELERY_TASK_MAX_RETRIES},
)
def send_email_task(to_email: str, subject: str, body: str):
    send_email(to_email, subject, body)