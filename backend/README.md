# KB Mail Backend

FastAPI backend for KB Mail.

## Stack

- Python 3.12
- FastAPI
- SQLAlchemy async
- PostgreSQL
- Redis
- Stalwart Mail Server
- `uv` for local workflow

## Local Development

```bash
uv run uvicorn app.main:app --reload --port 8000
```

The app expects configuration from `.env`.

## Test

```bash
uv run pytest
```

## Stalwart Integration

This backend keeps a server-managed mailbox credential per user so it can access JMAP on the user's behalf without exposing raw Stalwart credentials to the frontend.

Current strategy:

- Prefer Stalwart's current management JMAP model on `/api`
- Use `x:Domain/*` to resolve the configured mail domain
- Use `x:Account/*` to create/update/delete mailbox accounts
- Store a hidden mailbox `Password` credential on the Stalwart account for backend-to-Stalwart JMAP access
- Fall back to legacy `/api/principal` only when the target Stalwart deployment does not support the newer management JMAP path

Why not `AppPassword` objects yet:

- Current Stalwart docs say administrators can inspect and revoke a user's app passwords, but cannot create new app passwords on a user's behalf
- KB Mail still needs a backend-controlled credential that can be provisioned automatically during registration and rotated during password/account operations

## Important Config

- `STALWART_URL`: base URL of the Stalwart server
- `STALWART_ADMIN_USER`: admin user for provisioning
- `STALWART_ADMIN_PASS`: admin secret for provisioning
- `MAIL_DOMAIN`: mailbox domain used when creating accounts
- `DATABASE_URL`: PostgreSQL async connection string
- `REDIS_URL`: Redis connection string

## Notes

- Redis is optional for some cache paths, but auth-sensitive flows do not fully fail open.
- In non-debug mode, placeholder secrets are rejected at startup.
- Database schema alignment is enforced on startup by `app/schema_guard.py`.
