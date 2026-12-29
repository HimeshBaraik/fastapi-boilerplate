"""Development endpoints for submitting jobs and checking their progress."""

from uuid import UUID

from celery import Task, states
from fastapi import APIRouter, HTTPException, Request, Response, status
from kombu.exceptions import OperationalError
from redis.exceptions import RedisError

from app.core.celery_app import celery_app
from app.core.config import get_settings
from app.tasks import ping_worker, send_email_task

router = APIRouter(tags=["Background jobs"])


def enqueue(request: Request, response: Response, task: Task, **options) -> dict:
    try:
        job = task.apply_async(**options)
    except (OperationalError, RedisError) as exc:
        raise HTTPException(503, "Task queue unavailable") from exc
    except RuntimeError as exc:
        # Celery wraps failed result subscriptions after exhausting Redis retries.
        if not isinstance(exc.__cause__, RedisError):
            raise
        raise HTTPException(503, "Task results unavailable") from exc

    path = request.url_for("get_task_status", task_id=job.id).path
    response.headers["Location"] = path
    return {"task_id": job.id, "status_url": path}


# Celery publishes and reads results synchronously. FastAPI runs def routes
# in its thread pool so Redis I/O doesn't block the event loop.
@router.post("/test-celery", status_code=status.HTTP_202_ACCEPTED, summary="Queue a worker ping")
def test_celery(request: Request, response: Response):
    """Queue a ping. A running worker returns pong."""
    return enqueue(request, response, ping_worker)


@router.post("/test-email", status_code=status.HTTP_202_ACCEPTED, summary="Queue a test email")
def test_email(request: Request, response: Response):
    """Schedule a demo email to TEST_EMAIL_TO five seconds from now."""
    return enqueue(
        request,
        response,
        send_email_task,
        args=(
            get_settings().TEST_EMAIL_TO,
            "Your first Celery email",
            "FastAPI queued this email in Redis. A separate Celery worker prepared it.",
        ),
        argsrepr="(<email details hidden>)",
        countdown=5,
    )


@router.get("/test-celery/{task_id}", summary="Check a job's status and result")
def get_task_status(task_id: UUID):
    """Check a job once. PENDING can also mean an unknown or expired ID."""
    job = celery_app.AsyncResult(str(task_id))
    try:
        state = job.state
        result = job.result if state == states.SUCCESS else None
    except (OperationalError, RedisError) as exc:
        raise HTTPException(503, "Task results unavailable") from exc
    return {"task_id": str(task_id), "state": state, "result": result}
