# Authentication

The default base path is `/api/v1/auth`. Send JSON bodies and read successful
results from the response's `data` field. See the [endpoint list](api.md)
for all methods and paths.

## Local setup

Install dependencies with `uv sync`. For a new environment, copy `.env.example`
to `.env` and set `DATABASE_URL` and `JWT_SECRET_KEY`. Use a PostgreSQL database
with the asyncpg driver. Apply the existing migrations with
`uv run alembic upgrade head`, then start the API with
`uv run uvicorn app.main:app --reload`.

See [Supabase setup](supabase.md) to use a separate hosted PostgreSQL database.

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

## Roles and permissions

Run `uv run alembic upgrade head` before starting the updated app. The migration
assigns `user` to existing accounts. Signup assigns the same role, regardless of
any roles sent by the client. Every active account can still manage its own
sessions. The baseline role grants no administrative permissions.

An account can have multiple roles. `GET /me` returns its `roles` and the union
of their `permissions`. Protected routes check the database on each request, so
changes take effect with the same access token.

| Method and path | Required access |
| --- | --- |
| `GET /roles` | `roles:read` to list roles and their permissions |
| `GET /users/{user_id}/roles` | `roles:read` to inspect an account |
| `PUT /users/{user_id}/roles/{role}` | `admin` and `roles:manage` to grant a role |
| `DELETE /users/{user_id}/roles/{role}` | `admin` and `roles:manage` to revoke a role |

The migration grants both permissions to `admin`. No account becomes an admin
automatically. To bootstrap the first admin, verify the intended account's UUID
and run this once in PostgreSQL after replacing the placeholder.

```sql
INSERT INTO user_roles (user_id, role)
SELECT id, 'admin' FROM users
WHERE id = '<verified-user-uuid>' AND is_active
ON CONFLICT DO NOTHING
RETURNING user_id;
```

Confirm the UUID returned or check the account with `GET /me`. A zero-row
result means there was no matching active account or it already had the role.
Use the API for subsequent grants and revocations. Both operations are
idempotent. Changing your own assignments or the baseline `user` role returns
403. Missing or invalid authentication returns 401. Authorized requests for
unknown accounts or roles return 404.

Define additional roles and permission mappings in an Alembic migration.
Protect new endpoints with `Depends(require_permission("roles:read"))` or
`Depends(require_role("admin"))` from `app.dependencies.authorization`.

## Tests

Run `uv sync --dev` once, then `uv run pytest` from the project root.
To run only session tests, use `uv run pytest -k "session or logout"`.

Write async tests as plain `async def test_...` functions. pytest-asyncio runs
them automatically. Request the `client` fixture for an HTTPX client rooted at
`/api/v1/` or `db` for a SQLAlchemy async session. Each API request gets a
separate session on the same test database. Commit setup changes before
making a request. No running API server is needed.

The suite runs Alembic on in-memory SQLite by default. To exercise PostgreSQL,
set `TEST_DATABASE_URL` in the process environment to a PostgreSQL asyncpg URL
and run the same command. Use a test database with schema creation privileges.
Each test creates and drops its own randomly named schema.
