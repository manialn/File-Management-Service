from celery import Celery
from app.core.config import settings


celery_app = Celery(
    "file_management_service",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.worker.tasks"]
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,

    task_track_started=True,

    task_acks_late=True,
    task_reject_on_worker_lost=True,

    task_default_retry_delay=settings.CELERY_TASK_RETRY_DELAY,
    task_max_retries=settings.CELERY_TASK_MAX_RETRIES,
)