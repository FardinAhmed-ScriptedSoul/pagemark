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

## CI

GitHub Actions runs formatting, lint, type checks, unit/integration tests, dependency/security audits, and a Docker build for pull requests and pushes. Verify dependency license compatibility before release. CI must use local fixtures and no external vision providers; tests must not incur inference costs. Image publishing and deployment are not enabled without an explicitly configured target and credentials.
