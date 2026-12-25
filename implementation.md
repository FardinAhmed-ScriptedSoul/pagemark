# Pagemark — Implementation Plan

This plan follows the decisions in [blueprint.md](./blueprint.md). The two compared source specifications are preserved under `docs/source-blueprints/`; they are references, not competing implementation instructions.

## Delivery sequence

Use a build → test → review → push cycle for each coherent phase. Work only on branch `dev`; do not merge to `main` or open a PR. Push the approved architecture/docs first, then push tested implementation updates. Keep the worktree clean after each push.

### Phase 0 — Architecture and documentation (first push)

1. Preserve both original blueprints and document their tradeoffs.
2. Publish the canonical architecture, implementation plan, API contract, privacy policy, and Docker deployment guide.
3. Create `dev`, commit only these docs, and push `origin/dev`.
4. Confirm the branch and remote state before implementation.

**Acceptance:** canonical blueprint resolves conflicts; Docker/CI and privacy choices are documented; source specs remain available.

### Phase 1 — Reproducible foundation

1. Create frontend/backend monorepo skeleton and lockfiles.
2. Add typed configuration, SQLite schema/WAL setup, structured safe logging, and health/readiness routes.
3. Add non-root multi-stage Docker build, Compose API/worker services and persistent data volume.
4. Add GitHub Actions for format, lint, type-check, unit tests, dependency checks, and Docker build.

**Test:** clean dependency install, formatting/lint/type checks, API health/readiness, Compose build and startup.

### Phase 2 — Safe resumable upload and job ownership

1. Implement upload sessions, bounded 8 MiB chunks, duplicate-chunk idempotency, resume state, and final assembly.
2. Validate signature and PDF readability, configured size/page/disk budgets, and filenames.
3. Add random owner cookie, hashed ownership token, origin checks, and safe error responses.
4. Persist jobs and enforce state transitions; test deletion and abandoned-upload cleanup.

**Test:** valid/invalid/corrupt inputs; out-of-order, repeated, missing chunks; size/disk limits; cross-owner access; traversal attempts.

### Phase 3 — Durable conversion worker and progress

1. Implement inspection, per-page routing, native text extraction, OCR adapter, normalization, Markdown assembly, and output validation as testable modules.
2. Add atomic SQLite job claims, heartbeat/recovery, per-page persistence, cancellation, and bounded attempts.
3. Add status, SSE heartbeats, result/preview endpoints, rescan runs, and retention cleanup.

**Test:** generated text/scanned/mixed/blank/rotated fixtures; worker interruption and recovery; state machine; SSE/status reconnect; result/page coverage.

### Phase 4 — User interface

1. Build responsive upload, selected-file, upload-progress, queued/processing, partial/success/error, expired, and rescan states.
2. Add API-driven progress with SSE and polling fallback; persist/recover active job view after refresh.
3. Add safe Markdown preview, copy/download, cancel/delete, and conversion options.
4. Apply terminal-inspired palette and legacy-utility typography; verify keyboard use, contrast, reduced motion, and narrow screens.

**Test:** Vitest interaction/state tests, Playwright end-to-end happy/failure flows, accessibility checks, 360 px layout.

### Phase 5 — Hardening and final delivery

1. Review upload/resource limits, data isolation, error/log redaction, cleanup, and non-root container settings.
2. Run all CI checks, Docker build, and documented manual browser-to-download smoke test.
3. Record actual results and known limits; fix failures and rerun impacted checks.
4. Commit and push final tested work to `origin/dev`; verify remote branch and clean worktree.

**Acceptance:** all blueprint MVP criteria met by tests or clearly disclosed as an implementation limitation. Do not claim deployment or production readiness without a real deployment check.

## Follow-on plan — visual-to-text interpretation

1. Keep native extraction and local OCR as the default; add an explicit per-job option for visual analysis.
2. Support an operator-configured OpenAI-compatible vision endpoint, including local endpoints. Do not send page images unless the user selects the option; disclose that selected pages leave the machine when using a remote endpoint.
3. Render only pages containing images or vector drawings, at bounded resolution and under a configurable per-job page cap. Keep the source page number and OCR text as context.
4. Request structured output: figure type, concise description, visible labels, relationships, and optional Mermaid for flow/relationship diagrams. Use descriptions and relationship lists for charts or figures that do not map faithfully to Mermaid; state uncertainty rather than inventing details.
5. Preserve the local OCR/native result alongside the interpretation. Treat provider output as untrusted text, bound and validate it, and surface provider/format failures as per-page warnings without discarding recovered text.
6. Test opt-out/no-network behavior, request and response validation with a fake provider, scan/OCR plus diagram output, provider failure, page limits, and the full Docker job path. Keep the feature unavailable when its endpoint/model is not configured.

**Acceptance:** Markdown includes page-linked semantic descriptions and safe Mermaid source only when analysis was requested and returned valid output; original OCR text remains intact, and no image is sent externally by default.

## Git and scope rules

- Branch: `dev`; keep `main` unchanged.
- Push only commits on `dev`; user will create and merge the PR.
- Never commit `.env`, API keys, PDFs, generated output, or local databases.
- Do not push a failing test/build. If blocked by a missing external credential or service, document the exact gap rather than substituting a success-shaped result.
- Hosted vision, billing, accounts, and batch conversion remain outside the MVP; the explicitly opted-in visual-to-text follow-on above is the only vision scope in this request.

## Final report

Report the architecture, repository tree, setup/run commands, environment variables, test/build commands and actual outcomes, Docker commands, known limitations, security/privacy behavior, and a manual end-to-end checklist.
