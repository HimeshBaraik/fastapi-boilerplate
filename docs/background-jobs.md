# Celery and email

FastAPI submits a task. Redis keeps the message until a worker picks it up.
The worker runs the Python function and records the result in Redis. The API
returns HTTP 202 as soon as it queues the task, so the browser can do other
work while the email is being prepared.

```mermaid
sequenceDiagram
    participant Browser
    participant API as FastAPI
    participant Queue as Redis /1
    participant Worker as Celery worker
    participant Results as Redis /2
    Browser->>API: POST /api/v1/test-email
    API->>Queue: Publish task name, ID and arguments
    API-->>Browser: 202 with task_id and status_url
    Queue-->>Worker: Deliver the task
    Worker->>Worker: At the scheduled time, save a preview or submit to SMTP
    Worker->>Results: Store status and result for one hour
    Browser->>API: GET the returned status_url
    API->>Results: Look up the task ID
    API-->>Browser: State and result
```

## Run locally

For an isolated API, worker, database and queue, follow the [Docker guide](docker.md).
To run each process directly on your computer, follow the steps below.

1. Run `uv sync --locked` in the project root. Use the existing [.env setup](auth.md#local-setup).
   Keep `ENVIRONMENT=development` and `EMAIL_BACKEND=preview` for this exercise.
2. Start Redis if needed. On this Windows setup, check it with `Get-Service Redis`.
   By default, one Redis server on `127.0.0.1:6379` serves three logical databases.
   `REDIS_URL` uses `/0` for the existing Redis check, `CELERY_BROKER_URL` uses
   `/1` for the queue, and `CELERY_RESULT_BACKEND` uses `/2` for results.
   Set only `REDIS_URL` to move all three connections to a new server.
   Explicit Celery URLs take precedence if you need separate servers.
   Use the same settings in the API and worker.
3. In one terminal, run the API.

   ```powershell
   uv run uvicorn app.main:app --reload --reload-dir app
   ```

4. In another terminal, run the worker from the same directory.

   ```powershell
   uv run celery -A app.core.celery_app:celery_app worker --pool=solo --concurrency=1 --without-gossip --without-mingle --loglevel=INFO
   ```

   `-A` locates the Celery instance. `solo` runs one job at a time in the
   worker. The two `--without-` flags skip coordination between workers.
   Development mode also disables remote control because this project's
   Redis 5 server rejected a command used by Kombu's temporary control queues.
   The worker may log that it switched to RESP2. The local demo works with
   that protocol. Use Linux for deployment because [Celery does not officially
   support Windows](https://docs.celeryq.dev/en/stable/getting-started/introduction.html#what-do-i-need).

Restart the worker after editing tasks. Restart both processes after changing
the environment. Starting FastAPI alone does not start a worker.

## Render Key Value

Create a Free [Key Value instance](https://render.com/docs/key-value) in
the same Render workspace and region as the API. For this job queue, choose
`noeviction` and keep external access disabled. Set the web service's
`REDIS_URL` to the internal connection URL. Leave the two Celery URL overrides
unset. The internal host is reachable from Render's private network, so keep
using local Redis on your development machine.

If memory fills up, `noeviction` rejects new writes instead of discarding
existing jobs. [Free instances](https://render.com/docs/free) lose their
contents on restart. Use a durable broker for jobs you cannot afford to lose.

## Watch a job run

In [Swagger UI](http://127.0.0.1:8000/docs), expand **Background jobs**.
Use **Try it out** and **Execute** on `POST /api/v1/test-celery`, then paste
the returned ID into `GET /api/v1/test-celery/{task_id}`. A successful
worker returns `pong`. These [demo routes](api.md#development-only) are available
only in development.

Try the email job in PowerShell to see the delay.

```powershell
$base = 'http://127.0.0.1:8000'
$job = Invoke-RestMethod -Method Post -Uri "$base/api/v1/test-email"
$job
Invoke-RestMethod -Uri "$base$($job.status_url)"
Start-Sleep -Seconds 6
Invoke-RestMethod -Uri "$base$($job.status_url)"
Get-Content -LiteralPath "mail-preview/$($job.task_id).eml"
```

The demo uses `countdown=5` so you can check the status before the worker
runs the task. The reusable task has no built-in delay. Look for the same
task ID in the worker terminal and the preview filename. Git ignores previews.

| State | What it means |
| --- | --- |
| `PENDING` | No result yet. The task may be waiting, the ID may be unknown, or the result may have expired. |
| `STARTED` | The worker is running the task. A quick job can finish between checks. |
| `RETRY` | The worker will try again after a temporary rejection. |
| `SUCCESS` | The task returned `pong`, `preview_saved` or `smtp_accepted`. |
| `FAILURE` | Check the worker log for the task ID. |

If you see `PENDING` for a long time, check that the worker is running and
connected to the same queue. HTTP 503 indicates a connection problem with
the broker or result store. The existing `/test-redis` checks only `REDIS_URL`.

## Send via SMTP

Preview mode writes an email file on the worker's machine. To deliver to
a mailbox you control, configure the following values in your private
`.env`, then restart both processes.

```dotenv
EMAIL_BACKEND=smtp
EMAIL_FROM=verified-sender@example.com
TEST_EMAIL_TO=your-inbox@example.com
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_USERNAME=your-smtp-username
SMTP_PASSWORD=your-smtp-password
```

Replace the placeholders with your provider's details. For TLS from the start
of the connection, use `SMTP_SECURITY=ssl` and the provider's TLS port.
Plain SMTP is restricted to an unauthenticated local mail catcher.
The demo always sends to `TEST_EMAIL_TO`. Each POST queues one message.
`smtp_accepted` confirms acceptance by the SMTP server. Final mailbox delivery
can still fail.

## Reuse the task

In a synchronous handler, import the task and publish the arguments.

```python
from app.tasks import send_email_task

job = send_email_task.apply_async(
    args=("reader@example.com", "Welcome", "Your account is ready."),
    argsrepr="(<email details hidden>)",
)
```

`apply_async` publishes a message. Calling the task like a regular function
would run the email code in the caller. The demo uses synchronous FastAPI
routes so publishing runs in a thread pool. In an async route, offload the
publish call with `run_in_threadpool`. Do not wait for the worker with
`job.get()` in the request.

The worker validates the email and uses its own SMTP settings. Keep the
broker private because task arguments include message contents even when
their log representation is hidden. Temporary SMTP rejections trigger up
to three retries after 5, 10 and 20 seconds. Ambiguous disconnects do not
trigger automatic resends because the server may already have accepted the email.

Run `uv run pytest -q` for the automated tests. They use local fakes for
queue operations and never send external mail.
