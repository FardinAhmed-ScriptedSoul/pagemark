# API contract

The canonical API is versioned under `/api/v1`. All upload/job routes are owner-scoped. IDs are unguessable, but IDs alone are not authorization.

## Endpoints

| Method | Path | Expected behavior |
|---|---|---|
| GET | `/api/v1/health` | Liveness only |
| GET | `/api/v1/ready` | Database and private storage readiness |
| GET | `/api/v1/capabilities` | Advertise optional visual-analysis availability and page cap |
| POST | `/api/v1/uploads` | Create resumable upload session |
| PUT | `/api/v1/uploads/{upload_id}/chunks/{number}` | Store one bounded, repeat-safe chunk |
| GET | `/api/v1/uploads/{upload_id}` | Return received chunks for resume |
| POST | `/api/v1/jobs` | Validate completed PDF upload and queue conversion |
| GET | `/api/v1/jobs/{job_id}` | Current state, stage, page counts, warnings |
| GET | `/api/v1/jobs/{job_id}/events` | SSE updates with heartbeat |
| GET | `/api/v1/jobs/{job_id}/result` | Download generated Markdown |
| GET | `/api/v1/jobs/{job_id}/preview` | Return Markdown source for safe client rendering |
| POST | `/api/v1/jobs/{job_id}/rescan` | Create a new run using selected options/pages |
| POST | `/api/v1/jobs/{job_id}/cancel` | Request cancellation after current page |
| DELETE | `/api/v1/jobs/{job_id}` | Delete metadata and all associated files |

## Behavior

- Chunk uploads are 4 MiB maximum per chunk, bounded by configured total size, and idempotent for identical retries. Conflicting retries return a conflict error. The smaller chunk fits Vercel Functions' default request-body limit.
- Creation and state-changing routes validate `Origin`. The server sets an HttpOnly, SameSite cookie with a random owner token and stores only its hash. `Secure` is enabled for HTTPS deployments.
- SSE is a convenience stream, not the source of truth. Clients reconnect and use `GET /jobs/{id}` to recover status.
- Progress reports actual completed pages/stages. Omit numeric progress where there is no meaningful denominator.
- Rescans use a new run and do not replace the previous successful output until the new run succeeds.
- Preview must not render raw HTML or fetch remote images.
- `POST /api/v1/jobs` accepts `{"upload_id":"…","force_ocr":false,"analyze_visuals":false}`; rescan accepts the same options plus optional page numbers.
- Visual analysis is opt-in and returns `503 SERVICE_UNAVAILABLE` if no valid vision endpoint/model is configured. It runs only on pages with images or vector drawings and is capped by `MAX_VISION_PAGES`.
- Successful analysis adds a page-linked figure summary, visible labels/relationships, and best-effort Mermaid source for suitable diagrams. Verify generated relationships and Mermaid against the source PDF; non-flow figures may receive text only.

## Error envelope

```json
{
  "error": {
    "code": "INVALID_PDF",
    "message": "The uploaded file could not be opened as a valid PDF.",
    "request_id": "opaque-request-id"
  }
}
```

Do not expose stack traces, paths, secrets, OCR text, or document metadata beyond what the UI needs.
