# Pagemark

Pagemark converts PDFs into page-referenced Markdown with a private-by-default
processing pipeline.

## Project status

The MVP is built on the `dev` branch. It runs as separate API and worker
containers, with SQLite and private file storage on a persistent Docker volume.

## Run with Docker

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Open [http://localhost:8000](http://localhost:8000). The API readiness check
must pass and the worker must be running before a conversion can complete.
Uploaded PDFs and results stay in the `pagemark_data` volume and are removed
after the configured retention period.

For a TLS reverse proxy, set `DOMAIN` and run:

```powershell
docker compose --profile production up --build -d
```

Point the domain at the host and configure `PUBLIC_ORIGIN`, `ALLOWED_ORIGINS`,
and `COOKIE_SECURE=true` in `.env` for a public deployment.

Visual interpretation is optional. To enable it, configure an OpenAI-compatible
vision endpoint, model, and (if required) API key in `.env`. The UI keeps this
option off by default; selected page images and extracted text are sent to that
endpoint. The output includes a text summary and, when appropriate, best-effort
Mermaid source. Review it against the PDF. `MAX_VISION_PAGES` limits per-job
analysis; leave the endpoint variables empty to keep all processing local.

## Vercel frontend and Render API

The Vercel project root is `frontend/`; its `vercel.json` proxies `/api/*` to
the Render API. Configure the Vercel origin in Render's `ALLOWED_ORIGINS` and
set `COOKIE_SECURE=true` on Render. The API still needs persistent storage and
a running worker on Render for reliable conversions. See
[deployment notes](docs/deployment.md#vercel-frontend-and-render-api).

## Local development and checks

Backend (Python 3.12–3.14):

```powershell
py -3.13 -m pip install uv
py -3.13 -m uv sync --project backend --extra test
Set-Location backend
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\ruff.exe format --check app tests
```

Frontend (Node.js 24):

```powershell
Set-Location frontend
npm ci
npm run dev
```

In another terminal, run the API and worker from the repository root:

```powershell
Set-Location backend
$env:DATA_DIR = "..\data"
$env:PUBLIC_ORIGIN = "http://localhost:5173"
$env:ALLOWED_ORIGINS = "http://localhost:5173,http://localhost:8000"
.\.venv\Scripts\python.exe -m app.main
```

```powershell
Set-Location backend
$env:DATA_DIR = "..\data"
$env:PUBLIC_ORIGIN = "http://localhost:5173"
$env:ALLOWED_ORIGINS = "http://localhost:5173,http://localhost:8000"
.\.venv\Scripts\python.exe -m app.worker
```

The local Python process reads environment variables from its shell; `.env` is
loaded automatically by Docker Compose, not by the local Python command.

Frontend tests and production build:

```powershell
Set-Location frontend
npm test
npm run lint
npm run typecheck
npm run build
npm audit --audit-level=high
```

## Project documents

- [Canonical product and architecture blueprint](blueprint.md)
- [Build, test, and delivery plan](implementation.md)
- [Architecture comparison and decisions](docs/architecture.md)
- [API contract](docs/api.md)
- [File handling and privacy](docs/privacy.md)
- [Docker deployment](docs/deployment.md)
- [Compared source blueprints](docs/source-blueprints/)

## License

Pagemark is licensed under the GNU Affero General Public License v3.0 only.
Review the selected PDF dependencies' current license terms before distributing
modified builds.
