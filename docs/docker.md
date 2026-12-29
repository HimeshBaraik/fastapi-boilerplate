# Run the backend with Docker

The [Dockerfile](../Dockerfile) packages Python, the locked dependencies,
the app and its database migrations into an image. A container runs a copy
of that image. At startup, [the launch script](../deploy/start.sh) runs
Alembic migrations, then starts FastAPI and one Celery worker. If either
process exits, the script stops the other so the host can restart both.

## Try it locally

With Docker and Compose installed, run the commands below from the project
root. Keep your existing `.env`. On a fresh checkout, create it from
`.env.example` and set `JWT_SECRET_KEY` using the generation command in that
file. Compose reads that key and supplies its own local database and queue URLs.

```powershell
docker compose up --build -d --wait
Invoke-RestMethod http://127.0.0.1:8001/api/v1/ready
docker compose ps
```

[Compose](../compose.yaml) starts three containers. The backend listens on
your computer at port `8001`. PostgreSQL stores accounts and sessions. Valkey
provides a private Redis-compatible queue and result store. Both are isolated
from your normal development services and cloud accounts.

Open [Swagger UI](http://127.0.0.1:8001/docs) and run
`POST /api/v1/test-email`. Use the returned task ID with
`GET /api/v1/test-celery/{task_id}`. After about five seconds, expect
`SUCCESS` and `preview_saved`. See [how the queue works](background-jobs.md).

```powershell
docker compose logs --tail 30 backend
docker compose exec backend ls /srv/mail-preview
docker compose down
```

The last command removes the containers and their email previews. The named
PostgreSQL volume keeps the test accounts for your next run.

## Deploy the image on Render

1. Push the Dockerfile and project changes to GitHub. On Render, choose
   [New → Web Service](https://render.com/docs/web-services), connect the
   repository and choose the `main` branch.
2. Choose **Docker**, **Free**, and the same workspace and region as your
   existing [Key Value instance](background-jobs.md#render-key-value).
   Keep the root directory and Docker Command empty.
   [Render builds the image](https://render.com/docs/docker) from the
   repository and runs its default startup script. Compose is for local use.
3. Supply these private environment variables in the dashboard. Keep the
   values out of Git, logs and chat.

   | Variable | Value |
   | --- | --- |
   | `DATABASE_URL` | The [Supabase Session pooler URI](supabase.md) on port `5432`, including the password. |
   | `REDIS_URL` | The existing Key Value instance's internal URL. Celery derives its queue and result URLs automatically. |
   | `JWT_SECRET_KEY` | A new random signing secret of at least 32 bytes, used only for this deployment. |

4. Set the health check path to `/api/v1/ready` and deploy. Check the logs
   for migration completion and the Celery worker's ready message.
   Open the service URL with `/api/v1/ready` appended.

| Check | Meaning |
| --- | --- |
| `GET /api/v1/health` | FastAPI is responding. |
| `GET /api/v1/ready` | HTTP 200 when the seeded database role is present and Redis responds. HTTP 503 otherwise. This does not test the worker. |

The image defaults to `ENVIRONMENT=production`, `DEBUG=false` and console
logging. Uvicorn listens on `0.0.0.0` using Render's `PORT`. Swagger and
demo routes are development-only. When adding a frontend, set
`BACKEND_CORS_ORIGINS` to a JSON array such as `["https://app.example.com"]`.

### Limits of the free setup

This setup is for learning and testing. On [Render's free plan](https://render.com/docs/free),
the web service sleeps after 15 minutes without inbound traffic. The worker
sleeps with it. Queuing a job alone cannot wake the web service. Free Key Value
can lose queued jobs on restart. Use an always-on worker and durable queue
before relying on timely delivery. Email stays in preview mode and files are
temporary. No messages go to real inboxes.
