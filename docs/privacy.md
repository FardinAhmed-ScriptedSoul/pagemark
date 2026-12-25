# File handling and privacy

Pagemark handles uploaded PDFs as private, untrusted input.

## Processing

- PDFs, intermediate page renders, and generated Markdown are stored on a private data volume, outside static web assets.
- Internal file names are random; the submitted filename is display metadata only and is never used as a storage path.
- The API and worker do not execute PDF scripts or follow links embedded in a document.
- Text extraction and OCR run locally in the application containers.
- Markdown preview does not render raw HTML or fetch remote images.
- Vision analysis is disabled by default. Only when the user explicitly selects visual interpretation are rendered page images and extracted/OCR text sent to the operator-configured OpenAI-compatible endpoint; local and external endpoints are supported. The UI discloses that remote endpoints receive document content. Do not send real user documents through a provider's free tier.
- Visual descriptions and Mermaid are best-effort model output, not verified ground truth. The source OCR remains in the Markdown; common Mermaid directives, actions, links, and HTML tags are rejected. Uncertain relationships must be checked against the PDF before reuse.
- Logs must not include document contents, extracted text, passwords, or raw filenames.

## Ownership and deletion

- A random owner token is held in an HttpOnly, SameSite cookie; only a cryptographic hash is stored server-side. Every upload/job operation checks ownership.
- Upload concurrency and hourly quotas are enforced per owner. Public operators must add IP-level rate limiting at a trusted edge proxy.
- Default retention is 24 hours for original PDFs and Markdown results. Temporary renders should be deleted as soon as they are no longer needed.
- Page-level extracted Markdown is held in SQLite only while its job is retained; expiry removes the page rows, clears identifying job metadata, enables SQLite secure deletion, and checkpoints the WAL. Operators must also expire backups containing old data.
- The user can request immediate deletion. Cleanup also removes abandoned uploads and expired jobs.
- Retention is configurable by the deployment operator and must be reflected in the UI.

## Deployment responsibilities

Operators must use HTTPS, protect the data volume and backups, keep secrets out of source control, configure disk/resource limits, and restrict access to logs. A self-hosted deployment is responsible for its own retention and backup policy.
