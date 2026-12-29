"""Exercise the API without needing a live Redis instance or worker."""

from unittest.mock import Mock
from uuid import uuid4

import pytest
from kombu.exceptions import OperationalError
from redis.exceptions import RedisError

from app.core.celery_app import celery_app
from app.tasks import ping_worker, send_email_task


@pytest.mark.parametrize("path,task", [("test-celery", ping_worker), ("test-email", send_email_task)])
async def test_enqueue_returns_before_completion(client, monkeypatch, path, task):
    job_id = str(uuid4())
    publish = Mock(return_value=Mock(id=job_id))
    monkeypatch.setattr(task, "apply_async", publish)

    response = await client.post(path)

    assert response.status_code == 202
    url = f"/api/v1/test-celery/{job_id}"
    assert response.headers["Location"] == url
    assert response.json() == {"task_id": job_id, "status_url": url}
    publish.assert_called_once()
    if path == "test-email":
        assert publish.call_args.kwargs["countdown"] == 5
        assert publish.call_args.kwargs["args"][0] == "developer@example.com"


@pytest.mark.parametrize("state", ["PENDING", "STARTED", "RETRY", "FAILURE", "SUCCESS"])
async def test_job_status_hides_errors(client, monkeypatch, state):
    job_id = str(uuid4())
    result = "pong" if state == "SUCCESS" else RuntimeError("private details")
    lookup = Mock(return_value=Mock(state=state, result=result))
    monkeypatch.setattr(celery_app, "AsyncResult", lookup)

    response = await client.get(f"test-celery/{job_id}")

    lookup.assert_called_once_with(job_id)
    assert response.status_code == 200
    assert response.json() == {
        "task_id": job_id,
        "state": state,
        "result": "pong" if state == "SUCCESS" else None,
    }


async def test_broker_and_backend_unavailable(client, monkeypatch):
    publish = Mock(side_effect=OperationalError("private details"))
    monkeypatch.setattr(ping_worker, "apply_async", publish)
    response = await client.post("test-celery")
    assert response.status_code == 503
    assert "private details" not in response.text

    error = RuntimeError("Celery could not reconnect")
    error.__cause__ = RedisError("private details")
    publish.side_effect = error
    assert (await client.post("test-celery")).status_code == 503

    class FailedResult:
        @property
        def state(self):
            raise RedisError("private details")

    monkeypatch.setattr(celery_app, "AsyncResult", lambda task_id: FailedResult())
    response = await client.get(f"test-celery/{uuid4()}")
    assert response.status_code == 503
    assert "private details" not in response.text
