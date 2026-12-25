# Docker deployment

## Local development

The supported local path is Docker Compose. The API and worker are separate processes built from the same application image and share a persistent private data volume and SQLite database. Never mount the data volume into the frontend's public asset directory.

1. Copy `.env.example` to `.env` and set local values.
2. Build and start services with `docker compose up --build`.
3. Check `GET /api/v1/health` and `GET /api/v1/ready`.
4. Open the application at the documented local URL and run the manual upload/preview/download checklist in `implementation.md`.

Do not commit `.env`, local database files, uploaded PDFs, generated Markdown, or rendered page images.

## Production checklist

- Put Caddy or an equivalent maintained reverse proxy in front of the API and configure HTTPS.
- Set the public origin, secure cookies, CORS/origin policy, upload/page/time/disk limits, and 24-hour retention.
- Persist and back up the private data volume. SQLite plus local storage is a single-host deployment.
- Run API and worker as non-root users; apply CPU, memory, and disk limits.
- Configure the proxy to accept upload chunks and avoid buffering SSE responses.
- Add IP-level upload rate limits at the trusted edge proxy; the application quotas are per owner cookie.
- Verify cleanup, readiness, worker heartbeat/recovery, and one real browser-to-download conversion.
- Keep vision disabled unless the provider, data handling, cost limits, and user disclosure are deliberately configured.
- When enabling visual interpretation, configure a trusted OpenAI-compatible endpoint, restrict container egress as appropriate, set the page/image/time limits, and understand that opt-in jobs send rendered page images plus extracted text to that endpoint. HTTPS is recommended for remote providers; local endpoints may use the private host/container network.
- Do not expose the worker, database, or private data directory to the public network.

## Vercel frontend and Render API

The Vercel project should use `frontend/` as its Root Directory. Its
`frontend/vercel.json` rewrites `/api/*` to the Render web service at
`https://pagemark-1.onrender.com`, keeping browser API calls same-origin. Set
`PUBLIC_ORIGIN=https://page-mark-mp3j.vercel.app`,
`ALLOWED_ORIGINS=https://page-mark-mp3j.vercel.app` (plus any other required
origins), and `COOKIE_SECURE=true` on the Render service, not in the Vite
frontend. `render.env` is a local template; copy its values into Render's
Environment settings. Attach persistent storage mounted at `/data`.

The Render Docker image starts the API only. The worker is a separate process
in `compose.yaml` and must also run with access to the same database and files
for conversions to finish. A separate service with its own local disk will not
share the API's SQLite database or uploaded files. Plan a shared-storage/queue
design or run both processes together on a single persistent Render service.

## CI

GitHub Actions runs formatting, lint, type checks, unit/integration tests, dependency/security audits, and a Docker build for pull requests targeting `main` or `dev` and for pushes to any branch. After all checks pass, pushes to `main` deploy the Vercel frontend to production; pushes to other branches deploy previews. The deploy job runs from `frontend/`. Add the `VERCEL_TOKEN`, `VERCEL_ORG_ID`, and `VERCEL_PROJECT_ID` repository secrets in GitHub Actions before deployment can succeed. Disable Vercel's automatic Git deployments if using this workflow, to avoid duplicate deployments. CI must use local fixtures and no external vision providers; tests must not incur inference costs. Verify dependency license compatibility before release.
