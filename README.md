# KB Mail

KB Mail is a Vue 3 + FastAPI mail client backed by PostgreSQL, Redis/Memurai,
and Stalwart JMAP.

## Windows development startup

Run each long-lived process in its own PowerShell window. Start each window
from the cloned repository root.

### 1. Start Memurai with native PowerShell

```powershell
Start-Service -Name Memurai
memurai-cli.exe ping
```

`PONG` confirms Redis compatibility is available. Starting the Windows service
is the supported local path; do not launch a second ad-hoc `redis-server`.

### 2. Start PostgreSQL with native PowerShell

```powershell
Get-Service -Name 'postgresql*'
Start-Service -Name '<your-postgresql-service-name>'
```

Use the service name returned by the first command.

### 3. Start the backend

```powershell
Set-Location '.\backend'
if (-not (Test-Path '.env')) { Copy-Item '.env.example' '.env' }
uv sync --frozen
uv run python -m scripts.run_dev
```

Before the first start, replace the placeholder secrets and deployment-specific
`STALWART_URL`, `MAIL_DOMAIN`, and `DEV_API_ERROR_DOCS_URL` values in
`backend/.env`. The file is ignored by Git; `.env.example` contains only
anonymous examples safe to publish.

The native backend defaults to `http://127.0.0.1:8200`; override
`KBMAIL_BACKEND_HOST` / `KBMAIL_BACKEND_PORT` in `backend/.env`.
During native development, `app.main` checks the schema on startup and applies
pending Alembic migrations when `DEBUG=true` and `AUTO_MIGRATE_ON_STARTUP=true`.
Health endpoint:`http://127.0.0.1:8200/api/v1/health`.

### 4. Start the frontend

```powershell
Set-Location '.\frontend'
pnpm install --frozen-lockfile
pnpm dev
```

Vite serves `http://127.0.0.1:5200` and proxies `/api` to the backend at
`http://127.0.0.1:8200`. Override the pair in `frontend/.env.local` with
`KBMAIL_FRONTEND_PORT` / `KBMAIL_BACKEND_ORIGIN`.

## Quality gates

```powershell
Set-Location '.\backend'
uv run pytest -q -m "not integration"

Set-Location '.\frontend'
pnpm lint:check
pnpm type-check
pnpm test:coverage
pnpm build-only
```

The integration runner uses already-running local PostgreSQL and Memurai
services. It creates/uses only `kbmail_test` and
Redis DB 15; it refuses non-local hosts unless explicitly overridden:

```powershell
Set-Location '.\backend'
uv run python -m scripts.run_integration
```

The live Stalwart checks are intentionally separate because they create random
temporary accounts on the configured mail domain. The runner removes them in
`finally` blocks and still uses only `kbmail_test` for local database state:

```powershell
Set-Location '.\backend'
uv run python -m scripts.run_stalwart_integration
```

## Production containers

`docker-compose.prod.yml` builds the frontend nginx image and backend image,
keeps PostgreSQL/Redis internal, waits for dependency health, and runs Alembic
before starting Uvicorn. Supply production values through an ignored env file:

```powershell
docker compose --env-file .env.production -f docker-compose.prod.yml config
docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build
```

Production startup rejects placeholder application secrets. Keep credentials,
mail bodies, tokens, and test account data out of Git and CI artifacts.
