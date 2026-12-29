from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "fastapi_boilerplate",
    broker=str(settings.CELERY_BROKER_URL),
    backend=str(settings.CELERY_RESULT_BACKEND),
    include=["app.tasks"],
)
celery_app.conf.update(
    task_default_queue="fastapi_boilerplate",
    accept_content=["json"],
    task_serializer="json",
    result_serializer="json",
    task_track_started=True,
    result_expires=3600,
    # Redis 5 lacks the ZADD GT command used by Kombu's control queues.
    worker_enable_remote_control=settings.ENVIRONMENT != "development",
    # Bound connection waits in HTTP requests. Workers can reconnect separately.
    task_publish_retry=False,
    broker_transport_options={
        "max_retries": 0,
        "socket_connect_timeout": 2,
        "socket_timeout": 5,
    },
    redis_socket_connect_timeout=2,
    redis_socket_timeout=5,
    result_backend_transport_options={"retry_policy": {"max_retries": 1}},
)
