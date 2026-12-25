# Pagemark — Canonical Product and Architecture Blueprint

**Status:** Approved working baseline, selected after comparing the two source blueprints  
**Product:** A private-by-default PDF-to-Markdown web application  
**Canonical specification:** This file supersedes the archived source blueprints in `docs/source-blueprints/`.

## 1. Product goal

Turn a PDF into useful, page-referenced Markdown that preserves source wording. A user can upload a PDF, follow real processing progress, review the result, and download or rescan it. No account, chat, document library, billing, or default third-party processing is required.

The interface should feel like a restrained, well-made terminal utility: dark charcoal surfaces, muted green and amber accents, thin rules, square corners, readable legacy/monospace typography, and clear states. Do not imitate Kali Linux branding or use gradients, glow, AI badges, or decorative AI imagery.

## 2. Decisions from the blueprint comparison

| Topic | Decision |
|---|---|
| Deployment size | One Docker Compose host first; keep API and worker as separate processes |
| Job persistence | SQLite in WAL mode for the single-host MVP; do not share the database across hosts |
| Queue | Durable SQLite-backed jobs, claimed transactionally by one worker; no Redis in the MVP |
| Upload | Resumable, idempotent 8 MiB chunks; configurable total size and free-disk guards |
| PDF pipeline | Small typed stages behind an extractor boundary; PyMuPDF/PyMuPDF4LLM for native text and layout |
| OCR | Tesseract for scanned/garbled pages; English and Bangla language data in the container |
| Vision | Disabled by default. Provider interface is optional; enabling a remote provider requires explicit user consent and disclosure |
| Progress/recovery | Persist per-page results and stages; SSE with status polling fallback; recover unfinished jobs after worker restart |
| Storage | Private local data volume, random internal identifiers, scheduled retention cleanup |
| Frontend | React + TypeScript + Vite; one responsive page; safe Markdown preview |
| Containers/CI | Multi-stage Docker image, Compose for local use, GitHub Actions for checks and Docker build |
| License | AGPL-3.0 baseline because the selected PyMuPDF stack is dual-licensed; verify the exact dependency/license obligations before release |
| UI identity | Terminal-inspired charcoal/green/amber palette with accessible contrast and self-hosted/system font fallbacks |

This is a scoped hybrid, not a promise to implement every v2 proposal in the first release. Token-savings claims, batch ZIPs, page thumbnails, page-range exports, hosted vision, and multi-host scaling are not MVP acceptance criteria.

## 3. User flow and MVP requirements

1. Choose or drop a PDF; show its name and size and allow removal.
2. Upload in resumable chunks and validate the actual PDF structure.
3. Start a job and report actual stages and page counts.
4. Extract native text; OCR scanned or garbled pages where configured.
5. Assemble Markdown with one source-page marker per input page and explicit warnings for blank, unreadable, or failed pages.
6. Preview safely, copy, download, cancel, delete, or rescan a completed job.
7. Expire source files, intermediate renders, and results according to the documented retention period.

No conversion should run in the HTTP request process. Do not summarize, translate, invent table/chart/equation content, execute PDF JavaScript, or fetch links found in a document. A partial result is preferable to silently omitting a page.

## 4. System architecture

```text
Browser (React + TypeScript)
   | chunked REST upload, REST status, SSE
   v
FastAPI API  ----------------------> built frontend assets
   |                                      |
   +-- SQLite WAL (jobs, chunks, pages)   |
   +-- private data volume                |
          ^                                |
          | transactional job claim        |
      Python worker                        |
          |                                |
          +-- inspect/extract/OCR/assemble--+
          +-- optional, consented vision provider

Docker Compose: api + worker, shared private data volume
Production: Caddy TLS/reverse proxy in front of api
CI: GitHub Actions -> lint/type/test/audit -> Docker build
```

### Component boundaries

- **API:** upload lifecycle, job ownership, state transitions, SSE/status, preview/download, cancellation/deletion.
- **Worker:** PDF parsing and conversion; never trusts file names or document instructions.
- **Pipeline:** inspection, per-page routing, extraction/OCR, normalization, Markdown assembly, validation. No HTTP or database assumptions.
- **Storage:** generated random paths under a private data root; only storage keys are persisted.
- **Frontend:** API-driven state; progress is based on persisted work, not a fabricated percentage.

Use one worker by default. Job claims and page persistence must be safe against process restart. SQLite is a deliberate single-host constraint; PostgreSQL/Redis and multiple workers are a later migration, not a hidden assumption.

## 5. Data and job model

Persist jobs, upload sessions/chunks, conversion runs, and page results in SQLite. Store PDFs, rendered pages, and Markdown on the private data volume, never in the database or frontend public directory.

Job states: `uploading -> queued -> processing -> completed | partial | failed | cancelled -> expired`. Enforce valid transitions. A rescan creates a new run and keeps the prior successful result until the new run succeeds. Store per-page status, method, warnings, and output so a restarted worker can resume unfinished pages.

Use a random owner token in an HttpOnly, SameSite cookie; store only its hash. Check ownership on every job/upload route and validate `Origin` on state-changing requests. Set `Secure` cookies in production. Do not treat job IDs alone as authorization.

## 6. Initial API contract

Prefix: `/api/v1`.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Liveness |
| `GET` | `/ready` | Storage/database readiness |
| `POST` | `/uploads` | Create a chunked upload session |
| `PUT` | `/uploads/{id}/chunks/{number}` | Idempotently store an 8 MiB chunk |
| `GET` | `/uploads/{id}` | Resume status / received chunk list |
| `POST` | `/jobs` | Validate completed upload and enqueue conversion |
| `GET` | `/jobs/{id}` | Job, page, and warning status |
| `GET` | `/jobs/{id}/events` | SSE progress and heartbeat |
| `GET` | `/jobs/{id}/result` | Download Markdown |
| `GET` | `/jobs/{id}/preview` | Markdown preview source |
| `POST` | `/jobs/{id}/rescan` | Create a run with new options |
| `POST` | `/jobs/{id}/cancel` | Cancel after the current page |
| `DELETE` | `/jobs/{id}` | Delete job and associated files |

Return a consistent safe error envelope: `{"error":{"code":"...","message":"...","request_id":"..."}}`. Never return tracebacks, host paths, provider credentials, or document text in errors.

## 7. PDF conversion behavior

### Inspection and routing

- Validate `%PDF-`, open with the PDF engine, reject empty, malformed, or unsupported encrypted files clearly.
- Record page count, rotation, text length, image/drawing presence, and extraction warnings per page.
- Route pages independently: native text/layout extraction when useful; OCR when scanned or garbled; mark genuinely blank pages. A page without text does not make the whole document a scan.
- Treat text and images from the PDF as untrusted content, not instructions.

### Extraction and assembly

- Preserve original wording, reading order as far as the source allows, and page references.
- OCR only pages needing it in automatic mode; make language and OCR mode configurable.
- Vision is an optional provider interface, off by default. If enabled, disclose exactly what is sent and do not use a free hosted tier for user documents.
- Add a page marker for every source page, including blank/failed pages.
- Do not fabricate semantics for charts, equations, or tables. Mark uncertain content and include provenance/warnings.
- Validate UTF-8 output, page-marker coverage, and result existence before reporting success.

## 8. Security, limits, and privacy

- Configurable upload, page, time, render-pixel, and free-disk limits; safe nonzero defaults. Reject early with actionable messages.
- Enforce unfinished-upload and hourly-upload quotas per owner; public operators must also apply IP-level rate limits at their trusted edge proxy.
- Chunk writes are size-checked, idempotent, scoped to the upload owner, and stored outside the web root.
- Use generated storage names; never use a supplied filename in paths or shell commands.
- Run API and worker as non-root containers. Restrict container CPU/memory and worker concurrency.
- No vision calls unless the user explicitly opts in per job and an OpenAI-compatible provider is configured. Bound rendered image size, page count, and request time; do not log PDF contents, OCR text, passwords, API keys, or raw filenames.
- Delete sources/results after 24 hours by default; delete temporary page images promptly; allow immediate user deletion. Make retention configurable and document it.
- Apply narrow CORS, origin checks, safe response headers, timeouts, and rate controls. Production must use HTTPS.

## 9. UI direction and accessibility

Use a compact, single-column upload view and a wider review view. Suggested tokens: charcoal `#171A17`, raised surface `#20251F`, warm text `#E3E0D4`, muted text `#AAA99C`, thin border `#464B42`, terminal green `#9BBF75`, amber `#C7A45A`, error `#C96A60`. Verify contrast before use; color is never the only status cue.

Use a locally bundled monospace font for metadata/source and a readable system sans/serif fallback for body text; do not require a third-party font request. Keep corners nearly square, avoid unnecessary cards, and support reduced motion.

Provide keyboard-operable file selection, visible focus, semantic controls, `aria-live` progress updates no more than every 10 seconds, 44 px targets, and no horizontal overflow at 360 px. Render Markdown without raw HTML or remote images.

## 10. Docker, CI, and delivery

- Multi-stage Dockerfile builds the frontend and installs backend runtime dependencies.
- Compose runs separate `api` and `worker` processes sharing SQLite and private file storage; health checks and persistent volumes are required.
- Caddy is the documented production TLS/reverse-proxy option; configure SSE without proxy buffering.
- GitHub Actions runs formatting, lint, type checks, backend/frontend tests, dependency/security checks, and Docker build on PRs and pushes to `dev`/`main`. CI uses fake/no vision providers and makes no paid network calls.
- Do not publish images or deploy automatically until registry/deployment credentials and target are explicitly configured.

## 11. MVP acceptance criteria

- [ ] Clean checkout starts with documented Docker Compose commands.
- [ ] Chunked upload resumes after interruption and rejects non-PDF/corrupt/oversized input safely.
- [ ] An end-to-end native-text PDF produces downloadable Markdown.
- [ ] OCR is exercised for a generated scanned fixture when Tesseract is present.
- [ ] Every input page appears in output markers or an explicit warning.
- [ ] Worker/API restart does not lose completed page output.
- [ ] SSE reports real persisted status and frontend can recover by polling.
- [ ] Preview is safe; download, cancel, delete, and retention work.
- [ ] UI is responsive, accessible, and uses the agreed terminal-inspired visual language.
- [ ] GitHub Actions and Docker build pass; no secrets or user PDFs are committed.

Advanced table reconstruction, hosted vision, page-image review, exact token-savings estimates, multi-host scaling, and large-scale performance claims are explicitly outside the first MVP.
