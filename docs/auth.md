# Authentication

The default base path is `/api/v1/auth`. Send JSON bodies and read successful
results from the response's `data` field.

## Local setup

Install dependencies with `uv sync`. For a new environment, copy `.env.example`
to `.env` and set `DATABASE_URL` and `JWT_SECRET_KEY`. Use a PostgreSQL database
with the asyncpg driver. Apply the existing migrations with
`uv run alembic upgrade head`, then start the API with
`uv run uvicorn app.main:app --reload`.

## Sign in

1. Send `POST /signup` with `first_name`, `username`, `email` and `password`.
   The optional fields are `last_name` and `phone_number`. A successful signup
   returns HTTP 201. A duplicate email, username or phone number returns 409.
2. Send `POST /login` with `email`, `password` and optionally `device_name`.
   Each login creates a separate session and returns `data.user`,
   `data.access_token` and `data.refresh_token`.
3. Send `Authorization: Bearer <access_token>` on protected requests.
   In Swagger UI at `/docs`, paste just the access token into **Authorize**.

## Refresh a session

Send `POST /refresh` with `{"refresh_token": "<current refresh token>"}`.
Replace **both** tokens with the new pair. Allow only one refresh request at a
time per session. Reusing a rotated token while it is still within its JWT
lifetime revokes the entire session, including the replacement tokens. A 401
from refresh means the client needs to sign in again.

By default, access tokens last 15 minutes. Each refresh renews the 7-day
inactivity window up to a fixed 90-day limit from login.

## Protected routes

| Method and path | Result |
| --- | --- |
| `GET /me` | Current user profile |
| `GET /sessions` | Active sessions with device information and an `is_current` flag |
| `DELETE /sessions/{session_id}` | Revoke one session. Unknown or unowned IDs return 404. |
| `POST /logout` | Revoke the current session |
| `POST /logout-all` | Revoke all sessions for this user |

Revocation invalidates access and refresh tokens for the affected sessions.

## Tests

Run `uv run python -m unittest discover -s tests -v` from the project root.
The tests use in-memory SQLite and do not require a running PostgreSQL server.
