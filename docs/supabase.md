# Supabase PostgreSQL

FastAPI still handles sign-in, roles and sessions. Supabase hosts the database.
Alembic applies the same migrations used locally. It creates the tables and
seeds the roles and permissions without copying existing user accounts.

## Connect a new project

1. In the Supabase dashboard, select **Connect → Session pooler → URI**.
   Use port `5432`. This [connection mode](https://supabase.com/docs/guides/database/connecting-to-postgres)
   works over IPv4 and supports prepared statements.
2. Keep the development database in `.env`. Create a separate, Git-ignored
   `.env.deploy` in the project root. Put the full URI on one line as
   `DATABASE_URL=...`. Replace the entire password placeholder, including the
   brackets. Percent-encode special characters in the password.
3. For a new project, run the following from the project root. The normal
   [local setup](auth.md#local-setup) supplies the remaining settings.

```powershell
uv run --locked --env-file .env.deploy alembic upgrade head
uv run --locked --env-file .env.deploy alembic current
```

Check that the shell has no existing `DATABASE_URL` override before running these
commands. The current revision should show `(head)`. A normal local server
started without `--env-file .env.deploy` continues using the local database.
When hosting, set `DATABASE_URL` as a private runtime variable. Keep environment
files out of source control and container images.

## Find the tables

In Supabase **Table Editor**, select the `backend` schema. The app uses this
schema on Supabase so the authentication tables stay outside the default public
schema. Leave it out of the Data API's exposed schemas. The optional
`DATABASE_SCHEMA` setting selects a different schema. Keep its value consistent
between the app and Alembic. Changing the setting does not move existing data.

The SQL Editor can verify the migration without reading any account data.

```sql
SELECT version_num FROM backend.alembic_version;
SELECT name FROM backend.roles ORDER BY name;
```

## How the connection works

`app/db/connection.py` converts the copied URL to SQLAlchemy's asyncpg driver.
Both the app and Alembic verify the Supabase TLS certificate and hostname.
The public [Supabase root CA](https://supabase-downloads.s3-ap-southeast-1.amazonaws.com/prod/ssl/prod-ca-2021.crt)
is stored in `app/db/supabase-ca.crt`. Follow the [Supabase TLS guide](https://supabase.com/docs/guides/platform/ssl-enforcement)
to refresh it when the provider rotates the certificate.

Each API process uses up to five Supabase connections. Alembic opens its own
connection for the migration and closes it when the command finishes.
