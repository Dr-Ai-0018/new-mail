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
uv run python -m scripts.run_dev
```

The app expects configuration from `.env`. The native development server
defaults to `127.0.0.1:8200`; override `KBMAIL_BACKEND_HOST` or
`KBMAIL_BACKEND_PORT` in `.env` when needed.

## Test

```bash
uv run pytest
```

## Initial administrator bootstrap

Public registration never grants administrator privileges, including to the
first account or a username matching the deprecated `ADMIN_USERNAME` setting.
After registering and verifying the intended operator account, promote it once
from PowerShell:

```powershell
Set-Location '.\backend'
uv run python -m scripts.bootstrap_admin --username '<existing-username>'
```

The command refuses disabled users and refuses to promote a second initial
administrator. PostgreSQL serializes concurrent bootstrap attempts with a
transaction-scoped advisory lock. Further administrators can be managed through
the authenticated administration UI.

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
- `KBMAIL_ENV`: `development` (local data) or `production` (live data).

## Notes

- Redis is optional for some cache paths, but auth-sensitive flows do not fully fail open.
- In `KBMAIL_ENV=production`, placeholder secrets and development-only schema
  behavior are rejected at startup.
- Database schema alignment is enforced on startup by `app/schema_guard.py`.
