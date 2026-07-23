# KB Mail

KB Mail is a Vue 3 + FastAPI mail client backed by PostgreSQL, Redis/Memurai,
and Stalwart JMAP.

## Windows development startup

Run each long-lived process in its own PowerShell window.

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
Start-Service -Name 'postgresql-x64-17'
```

This workstation currently uses the `postgresql-x64-17` Windows service.

### 3. Start the backend

```powershell
Set-Location 'C:\path\to\KB Mail\backend'
uv sync --frozen
uv run python -m app.bootstrap_db
uv run uvicorn app.main:app --reload --port 8000
```

Health endpoint:`http://localhost:8000/api/v1/health`.

### 4. Start the frontend

```powershell
Set-Location 'C:\path\to\KB Mail\frontend'
pnpm install --frozen-lockfile
pnpm dev
```

Vite serves `http://localhost:5400` and proxies `/api` to port 8000.

## Quality gates

```powershell
Set-Location 'C:\path\to\KB Mail\backend'
uv run pytest -q -m "not integration"

Set-Location 'C:\path\to\KB Mail\frontend'
pnpm lint:check
pnpm type-check
pnpm test:coverage
pnpm build-only
```

On this Windows workstation, the integration runner uses the already-running
local PostgreSQL and Memurai services. It creates/uses only `kbmail_test` and
Redis DB 15; it refuses non-local hosts unless explicitly overridden:

```powershell
Set-Location 'C:\path\to\KB Mail'
Set-Location '.\backend'
uv run python -m scripts.run_integration
```

The live Stalwart checks are intentionally separate because they create random
temporary accounts on the configured mail domain. The runner removes them in
`finally` blocks and still uses only `kbmail_test` for local database state:

```powershell
Set-Location 'C:\path\to\KB Mail\backend'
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
