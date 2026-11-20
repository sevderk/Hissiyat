# Hissiyat

An AI-supported research platform for exploring human experience and social
patterns in online data. The research workspace supports local Google Trends
Explore CSV import, verified historical cases and clearly labeled simulations.
It prepares evidence packages for a local model and checks the generated
interpretation against those packages. Live providers remain permission-gated.

## Start the research workspace on Windows

After installing the local frontend dependencies and backend virtual environment
below, run from the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-workspace.ps1
```

The launcher opens <http://127.0.0.1:3084/tr>. It verifies and reuses a healthy
approved Qwen session on port 8091, or starts the existing verified local runtime
and model if the port is free. It also verifies the backend and browser proxy
before opening the workspace. Missing dependencies and incompatible listeners
produce a specific error. Existing default development services can stay running
on ports 3000 and 8000. Use `-WebPort`, `-ApiPort` or `-ModelPort` to choose other
free loopback ports and `-NoOpenBrowser` for checks without opening a window.
Use `-WithoutModel` to disable Qwen for the workspace, including when a model
is already listening locally. Results, evidence and NMF remain available. To
switch modes, restart that workspace or choose free `-WebPort` and `-ApiPort`
values. Different web ports use separate Next.js development outputs.

Choose **Choose a research question** to see which sources can answer it.
**Sources** includes the prepared Pol.is and Civil Comments cases and the
official Google Trends API readiness status. For **Search interest**, select
**Import CSV**, provide the original export and confirm that it matches the
Explore link. A saved draft and a finished result can be reopened in the same
browser session. **Results** lists previous runs, with scope and evidence kept
in local server memory for up to 24 hours. **Simulation lab** runs fictional
posts and comments through the same result history and contains the optional
local text analysis tool. **Methods** holds the model comparisons and detailed
validation. Select **Interpret with AI** on an eligible result when Qwen is ready.

The automatic Trends path supports scope validation and requires a reviewed
measurement and display profile plus a single-use owner-approved scope.
Live enablement awaits clarification and authorized acceptance. See
[B2 workspace behavior and test setup](docs/research-workspace.md).

For the current discovery-flow browser check, run
`node scripts/verify-research-entry.mjs` from `frontend` against a standard
loopback workspace. Set `FRONTEND_BASE_URL` for a different port. The script uses
a fictional CSV export and checks existing B0 restrictions. Set
`HISSIYAT_B1_VERIFY_MODEL=1` to include the existing local Qwen in the test.
See the [B3 route and interaction matrix](docs/research-workspace.md#b3-chrome-acceptance)
for the expanded stabilization and real-model checks.

The launcher grants no live-provider permissions, configures the workspace
backend independently of the project's `.env`, and works without Docker or PostgreSQL. It starts
no downloads. Use `-MiniLmDirectory` only with an existing verified local MiniLM
directory. Scoped provider runs remain separately configured as documented in
[topic and event research](docs/topic-event-research.md). The launcher prints the
location of local startup logs. Re-running it checks and reuses its healthy
services. Browse to the address it prints for the enabled local tools.

Phase 2B adds a [controlled synthetic text-import service](docs/controlled-ingestion.md)
with atomic test-only persistence, provenance and idempotency. It exposes no
ingestion endpoint and permits only reviewed synthetic fixtures in `hissiyat_test`.
Real-data ingestion remains disabled. See [Phase 2B validation](docs/validation-phase-2b.md).

## Requirements

- Windows with PowerShell.
- Node.js 24.x; verified locally with Node.js 24.4.1 and npm 11.4.2.
- Python 3.12; verified locally with Python 3.12.9 and pip 24.3.1.
- Git; verified locally with Git 2.47.0.windows.1.

Database readiness and integration tests require an existing working Docker
Desktop Linux engine and Docker Compose. The landing page, liveness endpoint and
unit tests work without PostgreSQL. Dependency downloads require network access.

## Local database setup

From the repository root, create consistent ignored environment files once:

```powershell
python -B scripts/configure_local_database.py
docker compose --project-name hissiyat-dev --file compose.yaml config --quiet
docker compose --project-name hissiyat-dev --file compose.yaml up -d --wait postgres
docker compose --project-name hissiyat-dev --file compose.yaml ps
```

The script refuses to overwrite existing configuration and does not print the
generated local password. The database binds only to `127.0.0.1:55432`. Starting
Compose creates project-specific Docker resources; an agent must obtain explicit
user approval before doing so. Stop without deleting data:

```powershell
docker compose --project-name hissiyat-dev --file compose.yaml stop postgres
```

See [local PostgreSQL development](docs/database-development.md) for prerequisites,
port changes, database health checks and troubleshooting. Do not reuse an
unrelated PostgreSQL instance or delete its data.

Starting PostgreSQL or the API does not apply migrations. After installing the
backend lock, inspect the migration state from `backend/`:

```powershell
.\.venv\Scripts\python.exe -B -m alembic heads
.\.venv\Scripts\python.exe -B -m alembic -x target=test current
.\.venv\Scripts\python.exe -B -m alembic -x target=development current
```

See [research schema and migrations](docs/research-schema.md) before applying
anything. Agents need explicit owner approval before persistent development
database changes. The new schema tests migrate only `hissiyat_test` inside a
transaction and roll back their DDL and synthetic rows afterward.

## Frontend setup and launch

Open a PowerShell terminal at the repository root:

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open <http://127.0.0.1:3000>. The root redirects to `/tr`, including when the
browser language is English. The language switcher navigates between `/tr` and
`/en`. The URL controls the locale; browser detection and locale cookies are
disabled. This lower-level launch is useful for frontend development. Use the
workspace launcher for interpretations and local research tools.

## Backend setup and launch

Open a second PowerShell terminal at the repository root:

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.lock.txt
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

If PowerShell prevents virtual environment activation, use the interpreter
directly without changing the execution policy:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Run backend commands from `backend/` so the application and optional `.env` file
resolve consistently. Local addresses:

- Health: <http://127.0.0.1:8000/api/v1/health> returns `{"status":"ok"}`.
- OpenAPI documentation: <http://127.0.0.1:8000/docs>.

The health endpoint reports application liveness only. Database readiness is
available separately at <http://127.0.0.1:8000/api/v1/health/ready>: HTTP 200 when
an authenticated `SELECT 1` succeeds, otherwise HTTP 503 with a generic response.
The localized dashboard requests fictional aggregates through a same-origin
Next.js route. The local FastAPI service supplies the aggregates without CORS
configuration or a database connection.

Configuration defaults allow liveness without a local environment file. The
database setup script above creates backend settings. For manual setup only:

```powershell
Copy-Item .env.example .env
```

Fill the blank password with a generated local-only value before using the
template. Configuration includes `HISSIYAT_SERVICE_NAME`, `HISSIYAT_ENVIRONMENT`
and `HISSIYAT_DATABASE_*`; see the database guide. The environment label is not a
production hardening switch. Do not place secrets in committed files.

## Validation

In `frontend/`:

```powershell
npm ls --depth=0
npm run typecheck
npm run lint
npm run build
```

To verify the production routes, stop the frontend development server with
Ctrl+C, start the production build, and run the route check in another terminal
opened at the repository root:

```powershell
npm run start
```

```powershell
Set-Location frontend
npm run test:routes
```

The check verifies the Turkish default, both translated pages, document language,
language links, localized missing pages, and matching nonempty message keys. It
requires a running frontend server. For a nondefault port, set
`$env:FRONTEND_BASE_URL = 'http://127.0.0.1:3001'` in that terminal first.

In `backend/`, without requiring activation:

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -c "from app.main import app; print(app.title)"
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m pytest -m integration
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/health'
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/health/ready'
```

HTTP commands require a running backend. Endpoint tests use an in-process client.
Default pytest deselects integration tests. The explicit integration command
requires the separate local `hissiyat_test` database and `backend/.env.test`;
missing configuration fails rather than silently skipping tests. Stop local
application servers with Ctrl+C.

## Dependency reproducibility

Frontend direct dependencies are pinned in `frontend/package.json`; use `npm ci`
with the repository's `package-lock.json` for the full resolved tree. Backend direct
dependencies are declared in `requirements.txt` and `requirements-dev.txt`;
`requirements.lock.txt` pins the complete tested development environment,
including transitive dependencies. Install the lock file for repeatable setup.
The Python lock was generated on Windows with Python 3.12; other platforms and
Python versions need separate verification. Package hashes are not included.

See `docs/environment.md` for versions and `docs/validation.md` for executed
checks, and `docs/validation-phase-1b.md` for database-phase results. A future intentional dependency update should regenerate the relevant
lock and rerun validation.

## Repository and current limits

```text
frontend/   Next.js App Router, TypeScript, Tailwind CSS, next-intl
backend/    FastAPI, input contracts, SQLAlchemy Core schema, Alembic, pytest
infrastructure/  PostgreSQL test-database initialization
scripts/    Local-only environment setup
compose.yaml  Isolated local PostgreSQL service
docs/       Architecture, environment and validation notes
```

Phase 2A defines five research tables and an explicit initial migration. Physical
trend persistence, authentication, data collection, background processing, NLP,
dashboards and deployment remain deferred. The approved first
pilot concerns education, career expectations and future uncertainty, using
English text; Turkish text is a parallel feasibility investigation. The platform
and input models remain domain-independent. Stack Exchange text, official Google
Trends CSV exports and Turkish Bluesky text are candidates only; none has final
collection or analysis approval. UI localization does not imply NLP support.

See [input contracts](docs/data-contracts.md) for implemented validation,
provenance metadata, safe error reporting and limitations. Synthetic fixtures are
test inputs, not research observations. The source proposal remains local,
unchanged and excluded from Git. The three approved foundation/contract/schema
commits have been published; Phase 2B changes remain uncommitted for review. See the historical
[Phase 1D validation](docs/validation-phase-1d.md) and current
[Phase 2A validation](docs/validation-phase-2a.md). Work beyond Phase 2B requires
explicit approval.
