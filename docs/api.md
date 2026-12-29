# API endpoints

Paths use the default `API_V1_PREFIX`. In development, open [Swagger UI](http://127.0.0.1:8000/docs) to try requests.
See [authentication and permissions](auth.md) and [background jobs](background-jobs.md) for examples.

The bearer column indicates whether you need an access token. [Role operations](auth.md#roles-and-permissions) also require specific permissions.

## All environments

| Feature | Method | Path | Bearer | Purpose |
| --- | --- | --- | --- | --- |
| Health | `GET` | `/api/v1/health` | No | Check that the API is running |
| Health | `GET` | `/api/v1/ready` | No | Check the database schema and Redis |
| Authentication | `POST` | `/api/v1/auth/signup` | No | Create an account |
| Authentication | `POST` | `/api/v1/auth/login` | No | Sign in and start a session |
| Authentication | `POST` | `/api/v1/auth/refresh` | No | Exchange a refresh token for a new token pair |
| Authentication | `GET` | `/api/v1/auth/me` | Yes | Get your profile, roles and permissions |
| Sessions | `POST` | `/api/v1/auth/logout` | Yes | End the current session |
| Sessions | `POST` | `/api/v1/auth/logout-all` | Yes | Sign out on all devices |
| Sessions | `GET` | `/api/v1/auth/sessions` | Yes | List your active sessions |
| Sessions | `DELETE` | `/api/v1/auth/sessions/{session_id}` | Yes | Revoke one of your sessions |
| Roles | `GET` | `/api/v1/auth/roles` | Yes | List roles and their permissions |
| Roles | `GET` | `/api/v1/auth/users/{user_id}/roles` | Yes | Get a user's roles and permissions |
| Roles | `PUT` | `/api/v1/auth/users/{user_id}/roles/{role}` | Yes | Grant a role |
| Roles | `DELETE` | `/api/v1/auth/users/{user_id}/roles/{role}` | Yes | Revoke a role |

## Development only

| Feature | Method | Path | Bearer | Purpose |
| --- | --- | --- | --- | --- |
| Development examples | `GET` | `/api/v1/exception-test` | No | Trigger a handled application error |
| Development examples | `GET` | `/api/v1/test-validation` | No | Validate the age query parameter |
| Development examples | `GET` | `/api/v1/test-yield` | No | Test dependency setup and cleanup |
| Development examples | `GET` | `/api/v1/test-db` | No | Check database connectivity |
| Development examples | `GET` | `/api/v1/test-redis` | No | Ping Redis |
| Development examples | `GET` | `/api/v1/test-auth` | Yes | Return the signed-in user's ID and email |
| Background jobs | `POST` | `/api/v1/test-celery` | No | Queue a worker ping |
| Background jobs | `POST` | `/api/v1/test-email` | No | Queue a test email |
| Background jobs | `GET` | `/api/v1/test-celery/{task_id}` | No | Check a job's status and result |

[Adding an endpoint](../app/api/README.md) · Regenerate this page with `uv run python -m scripts.generate_api_index`.
