# Architecture decisions and blueprint comparison

## Which document is authoritative?

[`../blueprint.md`](../blueprint.md) is the canonical specification. The original proposals are retained unchanged in [`source-blueprints/blueprint-v1.md`](source-blueprints/blueprint-v1.md) and [`source-blueprints/blueprint-v2.md`](source-blueprints/blueprint-v2.md). They are historical source material only.

## Comparison

| Concern | Source blueprint v1 | Source blueprint v2 | Selected baseline |
|---|---|---|---|
| Job infrastructure | Redis + Dramatiq; SQLite local, PostgreSQL production | SQLite WAL and one worker | SQLite WAL and separate API/worker processes for one host; migrate queue/database only when scaling requires it |
| Upload | Multipart upload | Resumable 8 MiB chunks | Resumable 4 MiB chunks with explicit size/disk limits |
| PDF extraction | PyMuPDF/PyMuPDF4LLM plus Camelot/pdfplumber candidates | PyMuPDF/PyMuPDF4LLM as one extraction model | Modular PyMuPDF pipeline; add table-specific tools only when fixtures demonstrate a gap |
| OCR | Tesseract wrapper | Tesseract through PDF engine | Tesseract adapter with English/Bangla data; avoid duplicating wrappers |
| Vision | Optional local Ollama | Hosted Gemini default option, Ollama alternative | Disabled by default; the visual-to-text extension uses an explicitly configured OpenAI-compatible endpoint and explicit per-job opt-in |
| Rescan | Reprocess retained PDF | Selected-page reuse/cache | New run, preserve old successful result; page cache only when correctness can be proven |
| UI | Warm paper, serif, green | Warm paper, serif, green | User-requested terminal/legacy feel: charcoal, restrained green/amber, mono accents |
| License | Not specified | AGPL-3.0 proposal | AGPL-3.0 baseline with dependency license verification before release |
| Scope | Broad robust conversion roadmap | Additional token estimates, page review, quotas, pricing, and more | Prioritize safe upload, text/OCR, progress, preview/download, deletion, Docker and CI; defer extras |

## Rationale and constraints

The v1 queue/database design is a better fit once there are multiple hosts or substantial concurrent jobs, but it is unnecessary operational overhead for a single-server first release. The v2 SQLite worker keeps deployment small. Resumable upload and page-level persistence are retained for recovery, but neither removes the need for conservative server-side limits.

The conversion must remain useful with no vision provider configured. A remote provider can receive sensitive page images and extracted text, so it must require explicit per-job consent and clear disclosure. OCR reads visible words; vision can summarize relationships but can still be wrong. Preserve OCR text, page references, and uncertainty so generated Mermaid can be checked.

SQLite WAL and a local data volume are single-host choices. Do not run multiple independent hosts against the same SQLite file. SQLite is not a substitute for object storage or a distributed queue at scale.

PyMuPDF/PyMuPDF4LLM license and package-version details must be checked against the exact versions selected. The implementation must not rely on an unverified version claim from either source blueprint.
