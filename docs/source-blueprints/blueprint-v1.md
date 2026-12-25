# PaperToMD --- Product & Engineering Blueprint

> **Purpose:** Build and deploy a focused web application that turns an
> uploaded PDF into a useful, structured Markdown (`.md`) document while
> preserving the information contained in text, tables, figures, charts,
> diagrams, and scanned pages as faithfully as practical.

**Document status:** Implementation specification\
**Product type:** Web application\
**Initial deployment target:** Single-server Docker deployment, designed
so processing workers and storage can be separated later\
**Working product name:** PaperToMD (rename freely)

------------------------------------------------------------------------

## 1. Product vision

A user visits the website, uploads a PDF, selects **Generate Markdown**,
waits while the document is processed, and downloads the resulting `.md`
file. If the result is not satisfactory, the user can rescan the same
PDF with different settings.

The product should feel like a small, dependable utility website: calm,
clear, quick to understand, and pleasant to use. It must not look like a
generic AI dashboard or a template assembled from oversized gradients,
glass cards, and decorative AI graphics.

### 1.1 Primary user journey

1.  Open the website.
2.  Select a PDF using the file picker or drag it into the upload area.
3.  See the filename, file size, and a clear remove/replace action.
4.  Select **Generate Markdown**.
5.  See honest processing progress and the current stage.
6.  When processing finishes, see a completion state and a **Download
    Markdown** action.
7.  Optionally preview the Markdown.
8.  If the result needs improvement, select **Rescan**, adjust available
    options, and generate a new version.
9.  Download the final file.

No account should be required for the first release. Do not add
unrelated features such as chat, prompt libraries, team workspaces,
document editors, or subscriptions to the MVP.

### 1.2 Product principles

-   **Preserve meaning:** retain content and document relationships, not
    just raw text.
-   **Be honest:** distinguish extracted text from OCR and
    machine-generated image descriptions.
-   **Never silently discard content:** report pages or visual elements
    that could not be processed.
-   **Simple by default:** a user should not need to understand OCR or
    model settings.
-   **Progress must be real:** show actual processing stages, not a
    fabricated percentage.
-   **Private by design:** temporary PDFs and generated files must be
    deleted according to a documented retention policy.
-   **Graceful degradation:** if visual analysis is unavailable, still
    produce a useful Markdown file and disclose what was not
    interpreted.

### 1.3 Important expectation

Markdown is a text format, not a lossless replacement for every PDF
feature. Some PDFs contain complex page layouts, handwriting,
low-resolution scans, embedded fonts, mathematical notation, or visual
meaning that cannot be recovered perfectly.

The application must aim for high-fidelity conversion and disclose
limitations. It must not promise that every visual detail or every PDF
can be converted perfectly.

------------------------------------------------------------------------

## 2. Scope

### 2.1 MVP --- required

-   PDF upload.
-   File validation and safe temporary storage.
-   PDF metadata and page-count inspection.
-   Page-by-page native text extraction.
-   OCR for scanned pages and image-only content.
-   Detection and extraction of embedded images.
-   Detection and extraction of tables where possible.
-   Optional visual analysis of figures, charts, and diagrams through a
    configurable vision provider.
-   Structured Markdown generation.
-   Page references in the Markdown output.
-   Background processing for long-running jobs.
-   Real processing-stage updates in the frontend.
-   Markdown preview.
-   Download generated `.md`.
-   Rescan/reprocess the same source PDF with changed options.
-   Clear errors and partial-success reporting.
-   Automated tests, Docker-based local development, and deployment
    documentation.

### 2.2 Explicitly out of scope for the first release

-   User accounts and authentication.
-   Permanent cloud document library.
-   Collaborative editing.
-   PDF editing or PDF-to-Word conversion.
-   Chat with the uploaded PDF.
-   Automatic translation.
-   Summarization that intentionally removes source detail.
-   Guaranteed perfect equation reconstruction.
-   Guaranteed semantic interpretation of every chart or image.
-   Multiple simultaneous export formats.
-   Billing and subscription management.

These can be considered only after the core conversion pipeline is
reliable.

------------------------------------------------------------------------

## 3. Recommended technology stack

Use a Python processing backend because the PDF, OCR, and
document-understanding ecosystem is substantially stronger there than in
a typical JavaScript backend.

  -----------------------------------------------------------------------
  Layer                   Technology              Why
  ----------------------- ----------------------- -----------------------
  Frontend                React + TypeScript +    Mature ecosystem, fast
                          Vite                    development, typed UI

  Styling                 CSS Modules + CSS       Precise visual design
                          custom properties       without a generic
                                                  utility-class aesthetic

  UI icons                Lucide React            Consistent, restrained
                                                  icons

  Backend API             Python + FastAPI        Async-friendly API,
                                                  validation, OpenAPI
                                                  documentation

  Request validation      Pydantic                Typed request and
                                                  response schemas

  PDF parsing             PyMuPDF (`fitz`)        Text, page geometry,
                                                  metadata, rendering,
                                                  and embedded-image
                                                  access

  Markdown extraction     PyMuPDF4LLM             Layout-aware
                                                  Markdown-oriented
                                                  extraction and table
                                                  support

  OCR                     Tesseract OCR +         Open-source OCR engine
                          `pytesseract`           with broad language
                                                  support

  Image processing        Pillow                  Image normalization,
                                                  conversion, and
                                                  preprocessing

  Table extraction        Camelot + pdfplumber    Useful for different
                          (fallback tools)        classes of text-based
                                                  PDF tables

  Job queue               Dramatiq                Background jobs without
                                                  running long
                                                  conversions inside API
                                                  requests

  Queue/broker            Redis                   Job dispatch, status
                                                  coordination, and
                                                  worker communication

  Live updates            Server-Sent Events      Simple one-way progress
                          (SSE)                   updates from backend to
                                                  browser

  Database                SQLite for local MVP;   Job metadata and
                          PostgreSQL for          processing state;
                          production              PostgreSQL supports
                                                  multi-worker deployment

  File storage            Local filesystem        Simple local setup and
                          initially;              a clear production
                          S3-compatible storage   migration path
                          later                   

  Frontend testing        Vitest + React Testing  Component and
                          Library                 interaction tests

  Browser testing         Playwright              End-to-end user journey
                                                  tests

  Backend testing         pytest + HTTPX          API and processing
                                                  tests

  Linting/formatting      Ruff, mypy, ESLint,     Consistent code quality
                          Prettier                

  Containers              Docker + Docker Compose Reproducible local and
                                                  production environments

  Reverse proxy           Caddy or Nginx          HTTPS termination and
                                                  routing

  CI                      GitHub Actions          Automated checks on
                                                  pull requests and
                                                  pushes
  -----------------------------------------------------------------------

### 3.1 Version policy

Do not copy arbitrary version numbers from this document. At project
initialization, choose mutually compatible stable releases, pin
dependencies, commit lock files, and update them deliberately. Use a
supported Python release and a current Node.js LTS release.

### 3.2 Why not put the entire system in Node.js?

Node.js is perfectly suitable for the frontend and could serve the API,
but Python has a more direct and mature ecosystem for PDF extraction,
OCR integration, page rendering, and document processing. Keeping the
processing pipeline in Python reduces integration friction.

------------------------------------------------------------------------

## 4. High-level system architecture

``` text
                         BROWSER
                            |
                            | HTTPS
                            v
                  FRONTEND (React + TS)
                  - Upload PDF
                  - Show file details
                  - Start conversion
                  - Show processing stages
                  - Preview Markdown
                  - Download / Rescan
                            |
                            | REST API + SSE
                            v
                  REVERSE PROXY
                  (Caddy or Nginx)
                            |
                            v
                    FASTAPI BACKEND
                  - Validate requests
                  - Create conversion job
                  - Store job metadata
                  - Return job ID
                  - Expose job status
                  - Serve result download
                            |
                  enqueue conversion job
                            |
                            v
                       REDIS BROKER
                            |
                            v
                    DRAMATIQ WORKER
                            |
                            v
                 DOCUMENT PROCESSING PIPELINE
                            |
          +-----------------+------------------+
          |                 |                  |
          v                 v                  v
     PDF INSPECTION     TEXT EXTRACTION       PAGE RENDERING
       PyMuPDF          PyMuPDF4LLM           PyMuPDF
          |                 |                  |
          |                 v                  v
          |             TABLE PARSING       OCR / IMAGE
          |             Camelot/pdfplumber   PROCESSING
          |                 |              Tesseract/Pillow
          +-----------------+------------------+
                            |
                            v
                    VISUAL ANALYSIS
                Optional vision provider
                (for charts, diagrams, figures)
                            |
                            v
                    CONTENT NORMALIZER
                            |
                            v
                    MARKDOWN ASSEMBLER
                            |
                            v
                    OUTPUT VALIDATOR
                            |
                            v
                   .md FILE + METADATA
                            |
              +-------------+-------------+
              |                           |
              v                           v
        FILE STORAGE                 JOB DATABASE
              |                           |
              +-------------+-------------+
                            |
                            v
                    FRONTEND DOWNLOAD
```

### 4.1 Architectural rule

The API process must not perform the entire conversion synchronously
inside the upload request. PDF processing can take seconds or minutes,
consume substantial memory, or fail on individual pages. The API should
create a job and dispatch it to a worker.

The worker owns the conversion pipeline. The API owns job creation,
status retrieval, event streaming, and result delivery.

------------------------------------------------------------------------

## 5. Repository structure

Use a monorepo so an agent can build, test, and run the whole product
from one repository.

``` text
papertomd/
├── apps/
│   └── web/
│       ├── public/
│       ├── src/
│       │   ├── app/
│       │   ├── components/
│       │   │   ├── upload/
│       │   │   ├── progress/
│       │   │   ├── preview/
│       │   │   └── common/
│       │   ├── pages/
│       │   ├── hooks/
│       │   ├── lib/
│       │   ├── styles/
│       │   ├── types/
│       │   ├── App.tsx
│       │   └── main.tsx
│       ├── tests/
│       ├── index.html
│       ├── package.json
│       └── vite.config.ts
│
├── services/
│   └── api/
│       ├── app/
│       │   ├── api/
│       │   │   ├── routes/
│       │   │   └── dependencies.py
│       │   ├── core/
│       │   │   ├── config.py
│       │   │   ├── logging.py
│       │   │   └── security.py
│       │   ├── db/
│       │   │   ├── models.py
│       │   │   ├── session.py
│       │   │   └── migrations/
│       │   ├── schemas/
│       │   ├── services/
│       │   │   ├── jobs.py
│       │   │   ├── storage.py
│       │   │   └── events.py
│       │   ├── workers/
│       │   │   └── tasks.py
│       │   └── main.py
│       ├── tests/
│       │   ├── unit/
│       │   ├── integration/
│       │   └── fixtures/
│       ├── pyproject.toml
│       └── Dockerfile
│
├── packages/
│   └── pdf_pipeline/
│       ├── inspection/
│       ├── extraction/
│       │   ├── native_text.py
│       │   ├── markdown.py
│       │   ├── tables.py
│       │   └── images.py
│       ├── ocr/
│       ├── vision/
│       ├── normalization/
│       ├── assembly/
│       ├── validation/
│       ├── models.py
│       └── pipeline.py
│
├── storage/
│   └── .gitkeep
├── docs/
│   ├── architecture.md
│   ├── api.md
│   ├── deployment.md
│   ├── privacy.md
│   └── troubleshooting.md
├── scripts/
├── tests/
│   └── fixtures/
├── .env.example
├── .gitignore
├── compose.yaml
├── Makefile
├── README.md
└── LICENSE
```

Do not put all processing code in `main.py`, a single worker function,
or one enormous conversion class. Keep extraction methods independently
testable.

------------------------------------------------------------------------

## 6. Frontend specification

### 6.1 Design direction: classic utility, not AI dashboard

The website should feel like a carefully designed desktop-era
productivity tool brought up to modern standards: editorial typography,
restrained colors, clear borders, generous whitespace, and excellent
interaction feedback.

Avoid:

-   Huge gradient hero sections.
-   Glowing purple/blue backgrounds.
-   Excessive rounded cards.
-   Decorative robot or AI illustrations.
-   Unnecessary dashboard navigation.
-   Animated counters pretending to show progress.
-   Too many colors and badges.
-   A page full of cards for a one-action product.

### 6.2 Visual identity

**Suggested palette**

  Token              Suggested value   Usage
  ------------------ ----------------- ---------------------------------
  `--page-bg`        `#F6F5F1`         Warm off-white page background
  `--surface`        `#FFFFFF`         Main content surface
  `--ink`            `#242824`         Primary text
  `--muted`          `#74776F`         Secondary text
  `--line`           `#E4E2DA`         Borders and separators
  `--accent`         `#315C4C`         Main action, links, progress
  `--accent-hover`   `#264A3C`         Hover state
  `--soft-accent`    `#EAF0EB`         Subtle selected/completed state
  `--danger`         `#A33D35`         Error states
  `--warning`        `#8B641E`         Warnings

Use CSS variables so the palette can be changed centrally. Maintain WCAG
AA contrast for normal text and visible focus indicators.

### 6.3 Typography

Use a deliberate two-font system:

-   **UI and body:** `Source Sans 3` --- readable, neutral, and
    practical.
-   **Editorial headings:** `Lora` --- restrained serif character that
    gives the page a document-oriented identity.
-   **Code/metadata:** system monospace stack.

Load fonts using `@font-face` from locally hosted, licensed font files
in production. If using Google Fonts during development, verify the font
license and provide system fallbacks. Do not make the page depend on a
third-party font request to remain usable.

Suggested CSS:

``` css
:root {
  font-family: "Source Sans 3", "Segoe UI", sans-serif;
  color: var(--ink);
  background: var(--page-bg);
}

h1, h2, .editorial {
  font-family: "Lora", Georgia, serif;
}

code, pre, .file-metadata {
  font-family: ui-monospace, "SFMono-Regular", Consolas, monospace;
}
```

### 6.4 Main page layout

A single-column layout is sufficient.

``` text
+-------------------------------------------------------------+
| PaperToMD                                      How it works  |
+-------------------------------------------------------------+
|                                                             |
|            Your PDF, in readable Markdown.                  |
|       Convert documents into clean, structured text.        |
|                                                             |
|  +-------------------------------------------------------+  |
|  |                                                       |  |
|  |       [document icon]                                 |  |
|  |                                                       |  |
|  |       Drop your PDF here                              |  |
|  |       or choose a file                                |  |
|  |                                                       |  |
|  |       PDF documents only                              |  |
|  |                                                       |  |
|  +-------------------------------------------------------+  |
|                                                             |
|  [filename.pdf]                              [Remove]       |
|  12.4 MB · 84 pages                                          |
|                                                             |
|  [                 Generate Markdown                    ]   |
|                                                             |
|  Text extraction · OCR for scans · Structured output         |
|                                                             |
+-------------------------------------------------------------+
|  Your files are temporary. See our file-handling policy.     |
+-------------------------------------------------------------+
```

The diagram is conceptual. The actual implementation should have
polished spacing, alignment, typography, responsive behavior, and
interaction states.

### 6.5 Required UI states

1.  **Idle:** upload area and short explanation.
2.  **File selected:** filename, file size, PDF page count when
    available, remove/replace action.
3.  **Uploading:** upload progress if the transport exposes reliable
    progress.
4.  **Queued:** job accepted; waiting for a worker.
5.  **Processing:** show the current real pipeline stage.
6.  **Completed:** success message, download button, preview option,
    rescan option.
7.  **Partial success:** output available, but some pages or visual
    items could not be fully processed.
8.  **Failed:** concise explanation, retry/rescan action where
    appropriate.
9.  **Expired:** result has expired; user must upload again.

### 6.6 Progress display

Use stage-based progress rather than fake precision.

Example stages:

-   Uploading PDF
-   Inspecting document
-   Extracting text
-   Reading scanned pages
-   Processing tables and figures
-   Assembling Markdown
-   Validating output
-   Ready to download

A progress bar can be indeterminate while a stage is running. Only show
a percentage if the worker can calculate it from actual completed work,
such as processed pages divided by total pages. Never show an invented
73% simply to make the UI feel active.

### 6.7 Markdown preview

The preview should:

-   Render headings, lists, tables, links, and code blocks.
-   Include a **View source** option for raw Markdown.
-   Avoid executing embedded HTML or scripts.
-   Sanitize rendered output.
-   Use a readable maximum line width.
-   Offer a download action without requiring preview.

Use `react-markdown` with `remark-gfm`. Do not enable raw HTML rendering
unless it is strictly necessary and safely sanitized. Prefer disabling
raw HTML.

### 6.8 Responsive and accessible behavior

-   Support desktop, tablet, and mobile widths.
-   Use semantic buttons and form controls.
-   Make the upload area keyboard accessible.
-   Provide visible focus rings.
-   Announce processing changes using an appropriate `aria-live` region.
-   Do not communicate status using color alone.
-   Support reduced-motion preferences.
-   Use sufficiently large click targets.
-   Make drag-and-drop an enhancement, not the only upload method.

### 6.9 Frontend packages

  Package                         Purpose
  ------------------------------- ---------------------------------------------------
  `react` / `react-dom`           UI
  `typescript`                    Type safety
  `vite`                          Development server and build
  `react-router-dom`              Optional routing; a single page may not need it
  `react-markdown`                Safe Markdown rendering
  `remark-gfm`                    GitHub-flavored Markdown support
  `lucide-react`                  Icons
  `zod`                           Client-side response/form validation where useful
  `vitest`                        Unit tests
  `@testing-library/react`        Component tests
  `@testing-library/user-event`   User interaction tests
  `playwright`                    Browser end-to-end tests
  `eslint`                        Linting
  `prettier`                      Formatting

Do not add a large component library just to render an upload box and a
few buttons. Build a small set of accessible components that match the
visual direction.

------------------------------------------------------------------------

## 7. Backend API design

Use REST endpoints for job creation and retrieval, plus Server-Sent
Events for progress updates.

### 7.1 API endpoints

  ---------------------------------------------------------------------------------
  Method                  Endpoint                          Purpose
  ----------------------- --------------------------------- -----------------------
  `GET`                   `/api/v1/health`                  Liveness check

  `GET`                   `/api/v1/ready`                   Readiness check for
                                                            dependencies

  `POST`                  `/api/v1/jobs`                    Upload PDF and create
                                                            conversion job

  `GET`                   `/api/v1/jobs/{job_id}`           Retrieve status and
                                                            metadata

  `GET`                   `/api/v1/jobs/{job_id}/events`    SSE progress stream

  `GET`                   `/api/v1/jobs/{job_id}/result`    Download generated
                                                            Markdown

  `GET`                   `/api/v1/jobs/{job_id}/preview`   Retrieve Markdown for
                                                            preview

  `POST`                  `/api/v1/jobs/{job_id}/rescan`    Create a new run from
                                                            retained source PDF and
                                                            new options

  `DELETE`                `/api/v1/jobs/{job_id}`           Delete job and
                                                            associated files
  ---------------------------------------------------------------------------------

### 7.2 Job creation

`POST /api/v1/jobs` should accept multipart form data:

-   `file`: PDF upload.
-   `ocr_mode`: `auto`, `always`, or `off`.
-   `visual_analysis`: `auto`, `on`, or `off`.
-   `output_detail`: `standard` or `high`.
-   `language`: optional OCR language selection.

The frontend should send sensible defaults. Do not expose a large
settings panel in the initial UI. Advanced settings can live behind a
discreet **Conversion options** disclosure.

Example response:

``` json
{
  "job_id": "opaque-random-id",
  "status": "queued",
  "created_at": "ISO-8601 timestamp",
  "page_count": 84,
  "status_url": "/api/v1/jobs/opaque-random-id",
  "events_url": "/api/v1/jobs/opaque-random-id/events"
}
```

### 7.3 Job status response

``` json
{
  "job_id": "opaque-random-id",
  "status": "processing",
  "stage": "ocr",
  "stage_label": "Reading scanned pages",
  "pages_total": 84,
  "pages_completed": 31,
  "progress": {
    "completed": 31,
    "total": 84
  },
  "warnings": [],
  "result_available": false
}
```

The `progress` object may be absent or indeterminate for stages where a
meaningful denominator is unavailable.

### 7.4 Job status values

Use a finite state machine:

``` text
created -> queued -> processing -> completed
                              \-> partial
                              \-> failed

created / queued -> cancelled
completed / partial / failed -> expired (after retention cleanup)
```

Define allowed transitions in code. A job must not move from `completed`
back to `processing`; a rescan creates a new run linked to the original
job or source document.

### 7.5 SSE event example

``` text
event: progress
data: {"stage":"extracting_text","pages_completed":12,"pages_total":84}

event: progress
data: {"stage":"ocr","pages_completed":25,"pages_total":84}

event: completed
data: {"status":"completed","result_available":true}
```

Send periodic heartbeat comments so proxies do not silently close idle
connections. The frontend must reconnect if the stream disconnects and
fall back to polling the job endpoint.

### 7.6 Error format

Use a consistent response:

``` json
{
  "error": {
    "code": "INVALID_PDF",
    "message": "The uploaded file could not be opened as a valid PDF.",
    "request_id": "opaque-request-id"
  }
}
```

Do not expose stack traces, local filesystem paths, internal service
names, or secrets to the browser.

------------------------------------------------------------------------

## 8. PDF processing pipeline

This is the most important part of the application.

Build the pipeline as a sequence of small, independently testable
stages. Each stage should receive a typed document representation and
return structured results plus warnings.

### Stage 1 --- Secure upload and file validation

**Tools:** FastAPI `UploadFile`, `python-magic` or equivalent content
inspection, PyMuPDF validation.

Tasks:

1.  Accept only PDF uploads.
2.  Check extension and actual file signature; never trust the filename
    alone.
3.  Stream the upload to temporary storage instead of reading an
    arbitrarily large file into RAM.
4.  Generate a random internal storage name.
5.  Reject empty files.
6.  Check whether the PDF can be opened.
7.  Check encryption/password protection.
8.  Detect malformed or suspicious documents.
9.  Record upload size and a cryptographic hash.
10. Create the job record.

Security requirements:

-   Do not use the user-provided filename as a filesystem path.
-   Prevent path traversal.
-   Apply request timeouts and upload-rate controls.
-   Store uploads outside the publicly served web directory.
-   Treat all uploaded PDFs as untrusted input.
-   Run PDF parsing in an isolated worker/container with restricted
    permissions.
-   Consider antivirus scanning as a later production enhancement.

### Stage 2 --- PDF inspection

**Primary package:** PyMuPDF.

Extract:

-   Number of pages.
-   Page dimensions and rotation.
-   PDF metadata (title, author, creation date, if present).
-   Per-page text length.
-   Text blocks and bounding boxes.
-   Embedded images and image references.
-   Whether pages appear to be scanned or image-dominant.
-   Encryption and parsing warnings.

Create a page inventory. Example:

``` json
{
  "page_number": 3,
  "width": 595,
  "height": 842,
  "rotation": 0,
  "native_text_characters": 0,
  "embedded_image_count": 1,
  "likely_scanned": true
}
```

Do not decide that an entire PDF is scanned just because one page has no
native text. Make the decision per page.

### Stage 3 --- Native text extraction

**Primary packages:** PyMuPDF and PyMuPDF4LLM.

Tasks:

-   Extract text page by page.
-   Preserve heading hierarchy where it can be inferred.
-   Preserve paragraph boundaries.
-   Preserve reading order as far as layout analysis allows.
-   Preserve lists and numbered sections.
-   Preserve links where useful.
-   Preserve page numbers as source references.
-   Avoid duplicating headers and footers on every page where they are
    clearly repetitive.
-   Keep the original wording. Do not summarize or rewrite source text.

Use PyMuPDF4LLM as a strong baseline for Markdown-oriented extraction,
but do not assume it will solve every layout. Keep an extraction adapter
so it can be replaced or supplemented without rewriting the pipeline.

### Stage 4 --- OCR for scanned pages

**Tools:** Tesseract OCR, `pytesseract`, Pillow, and PyMuPDF page
rendering.

Process only pages that need OCR unless the user selects `always`.

Recommended flow:

1.  Render the page at a configurable resolution (start around 250--300
    DPI for ordinary document scans).
2.  Convert to grayscale where appropriate.
3.  Apply conservative preprocessing: deskew, thresholding, and noise
    reduction only when needed.
4.  Run Tesseract with the selected language data.
5.  Capture text and confidence information if available.
6.  Preserve line and paragraph boundaries where possible.
7.  Record the page number and OCR method.
8.  Mark low-confidence or unreadable pages in the job warnings.

Do not blindly apply aggressive image processing. It can destroy thin
fonts, mathematical symbols, and faint text.

Tesseract is an OCR engine, not a visual reasoning model. It can
recognize text in a chart but cannot reliably explain what the chart
means.

### Stage 5 --- Tables

**Tools:** Camelot and pdfplumber, with PyMuPDF4LLM extraction as
another candidate.

Use different strategies according to the page:

-   Text-based tables with clear lines: try Camelot's lattice mode.
-   Text-based tables without ruling lines: try stream mode.
-   General page/table detection: use pdfplumber as a fallback.
-   Scanned tables: OCR the page and attempt reconstruction only when
    the structure is sufficiently clear.

Output tables as Markdown tables when practical.

For complex tables:

-   Preserve column headers.
-   Preserve row order.
-   Preserve units and footnotes.
-   Avoid merging unrelated cells.
-   If the table is too complex to represent reliably, include a clear
    placeholder and a warning rather than inventing relationships.

Example:

``` markdown
### Table 2 — Annual Revenue

| Year | Revenue | Growth |
|---|---:|---:|
| 2022 | 120 | 8% |
| 2023 | 138 | 15% |

_Source: PDF page 7._
```

Do not assume every aligned block of text is a table.

### Stage 6 --- Images, charts, and diagrams

**Tools:** PyMuPDF, Pillow, OCR, and an optional vision-language model
provider.

The pipeline must distinguish three different tasks:

1.  **Image extraction:** retrieve the actual embedded image or render
    the relevant page region.
2.  **Text recognition:** read labels and words inside the visual.
3.  **Semantic interpretation:** explain what a chart, diagram,
    screenshot, or illustration represents.

The first two can be performed with PDF/image tools and OCR. The third
generally requires a vision-language model or a human.

#### 6.1 Image extraction

-   Extract embedded images where possible.
-   Deduplicate identical image data using a hash.
-   Record the page number and image position.
-   Render page crops for vector diagrams or figures that are not stored
    as separate image objects.
-   Keep a relationship between each visual asset and its source page.

#### 6.2 Optional vision provider

Define a provider interface instead of tightly coupling the application
to one model:

``` python
from typing import Protocol

class VisionProvider(Protocol):
    def describe_image(
        self,
        image_bytes: bytes,
        context: str | None = None
    ) -> str:
        ...
```

Possible initial provider:

-   **Ollama** running a locally available vision-language model, such
    as a compatible Qwen2.5-VL model.

Other compatible providers can be added later behind the same interface.

Important deployment consideration: a vision model can require
substantial RAM, VRAM, disk space, and processing time. Do not bundle a
large model into the default web container. Treat visual semantic
analysis as an optional worker capability. If no provider is configured,
perform image extraction and OCR and mark the visual as not semantically
interpreted.

Do not silently send private PDFs to a third-party model provider. Any
external provider must be explicitly configured, documented, and
disclosed to users.

#### 6.3 Visual description instructions

When a vision provider is enabled, ask it to describe only what is
visible:

-   Type of visual (chart, flowchart, screenshot, photograph,
    illustration).
-   Main subject or purpose.
-   Visible labels and text.
-   Axes, units, legends, and series for charts.
-   Nodes, arrows, and relationships for diagrams.
-   Important visual relationships.
-   Any uncertainty or unreadable region.

The model must not invent missing values or claim a trend that cannot be
read.

Example Markdown:

``` markdown
### Figure 3 — System Architecture

**Description:** The diagram shows a client connecting to an API
gateway. The gateway routes requests to three backend services.

**Visible labels:** Client, API Gateway, User Service,
Order Service, Inventory Service.

**Source:** PDF page 12.

> Note: Description generated by an automated vision model.
> Verify the original figure for exact layout and small labels.
```

### Stage 7 --- Mathematical content and equations

Mathematical extraction needs special handling.

-   Preserve native text equations when the PDF exposes them.
-   Preserve Unicode mathematical symbols where reliable.
-   Use LaTeX-style notation when the source structure can be recovered.
-   Do not claim exact equation recognition from OCR.
-   For uncertain equations, preserve a rendered page crop or mark the
    equation as requiring verification.
-   Keep subscripts, superscripts, fractions, and matrices intact where
    possible.

A future optional math OCR provider can be added, but it should not be a
hidden dependency of the MVP.

### Stage 8 --- Content normalization

Different extractors return different structures. Convert all outputs to
a common internal representation before generating Markdown.

Suggested model:

``` python
from dataclasses import dataclass, field
from typing import Literal

ContentKind = Literal[
    "heading", "paragraph", "list", "table",
    "image", "figure_description", "equation",
    "page_break", "warning"
]

@dataclass
class ContentBlock:
    kind: ContentKind
    text: str | None = None
    page_number: int | None = None
    level: int | None = None
    data: dict = field(default_factory=dict)
    extraction_method: str | None = None
    confidence: float | None = None
```

Keep source order and page references. If multiple extractors return the
same content, deduplicate carefully without deleting legitimate repeated
text.

### Stage 9 --- Markdown assembly

The assembler converts normalized blocks into one Markdown document.

Recommended output structure:

``` markdown
# Original Document Title

> Converted from `original-file.pdf`
> Pages: 84
> Conversion date: YYYY-MM-DD
> Extraction: Native text + OCR + optional visual analysis

## Document Information

- Original filename: original-file.pdf
- Total pages: 84
- Processing status: Complete

---

## 1. Introduction

Original extracted content...

### Figure 1 — Overview

Description of the figure, if available.

_Source: PDF page 4._

---

## 2. Methodology

Original extracted content...

### Table 1 — Results

| Metric | Value |
|---|---:|
| Example | 42 |

_Source: PDF page 11._

---

## Extraction Notes

- Pages processed: 84/84
- OCR pages: 12
- Visual descriptions: 7
- Items requiring verification: 2
```

This is an example, not a requirement to invent headings. Use the
document's actual headings when they can be recovered.

Rules:

-   Preserve source content; do not summarize by default.
-   Keep page references in a consistent format.
-   Use horizontal rules only at sensible section boundaries.
-   Avoid excessive blank lines.
-   Escape Markdown-sensitive text where necessary.
-   Do not include internal temporary paths.
-   Use stable relative asset references only if the product
    intentionally exports assets alongside the Markdown. The MVP should
    prefer inline textual descriptions so a single `.md` file remains
    useful on its own.
-   Do not create broken local image links in a Markdown file that
    contains no accompanying image folder.
-   Include a short extraction notes section when relevant.

### Stage 10 --- Output validation

Before marking a job complete:

-   Confirm the output file exists and is non-empty.
-   Confirm it is valid UTF-8.
-   Confirm the file has Markdown content.
-   Confirm page references are within the document page count.
-   Check for obvious duplicated blocks.
-   Check for missing page results.
-   Check that table output is syntactically reasonable.
-   Record warnings and partial failures.
-   Ensure the final output does not expose internal storage paths or
    secrets.

Do not use a simplistic rule that rejects a valid short PDF because its
output is shorter than a guessed character threshold.

------------------------------------------------------------------------

## 9. Rescan behavior

Rescan must be a real reprocessing operation, not a button that
downloads the same file again.

### 9.1 User experience

After completion, show:

-   Download Markdown
-   Preview Markdown
-   Rescan

Selecting Rescan opens a small options panel:

-   OCR: Automatic / Always / Off
-   Visual analysis: Automatic / On / Off
-   Detail: Standard / High

The default configuration should work for most users.

### 9.2 Backend behavior

-   Keep the source PDF temporarily available according to the retention
    policy.
-   Create a new conversion run with a new run ID.
-   Store the configuration used for that run.
-   Never overwrite the previous result before the new run succeeds.
-   Keep the old result downloadable until the new result is ready or
    the job expires.
-   If the source file has already expired, explain that the user must
    upload it again.

------------------------------------------------------------------------

## 10. Data model

Use SQLAlchemy 2.x and Alembic if using PostgreSQL. SQLite can be used
for local development, but test migrations and concurrency against
PostgreSQL before production.

### 10.1 `conversion_jobs`

Suggested fields:

  -----------------------------------------------------------------------
  Field                   Type                    Description
  ----------------------- ----------------------- -----------------------
  `id`                    UUID/string             Opaque job identifier

  `status`                enum/string             queued, processing,
                                                  completed, partial,
                                                  failed, expired

  `original_filename`     string                  Sanitized display
                                                  filename

  `source_storage_key`    string                  Internal storage
                                                  identifier

  `result_storage_key`    string/null             Generated Markdown
                                                  identifier

  `file_size_bytes`       integer                 Uploaded file size

  `page_count`            integer/null            Inspected page count

  `current_stage`         string/null             Current pipeline stage

  `pages_completed`       integer                 Completed pages

  `warnings_json`         JSON                    Processing warnings

  `options_json`          JSON                    Conversion
                                                  configuration

  `error_code`            string/null             Safe machine-readable
                                                  error

  `created_at`            timestamp               Creation time

  `started_at`            timestamp/null          Processing start

  `completed_at`          timestamp/null          Completion

  `expires_at`            timestamp               Cleanup deadline
  -----------------------------------------------------------------------

### 10.2 `conversion_runs`

Optional but recommended for rescan history:

-   `id`
-   `job_id`
-   `status`
-   `options_json`
-   `result_storage_key`
-   `warnings_json`
-   `created_at`
-   `completed_at`

Use a new run record for each rescan. This makes debugging and result
comparison easier.

### 10.3 Avoid storing unnecessary data

Do not store the full PDF binary in PostgreSQL. Store file objects on
disk or in object storage and keep their identifiers in the database.

------------------------------------------------------------------------

## 11. File handling and storage

### 11.1 Local development

Use a mounted `storage/` directory with separate subdirectories:

``` text
storage/
├── uploads/
├── results/
├── temp/
└── assets/
```

Do not commit user PDFs, generated documents, or temporary page images.

### 11.2 Production

For a single-server deployment, a persistent volume can work initially.
For a scalable deployment, use S3-compatible object storage such as
MinIO or a managed object-storage service.

Keep storage access behind a `StorageBackend` interface so local disk
and object storage can be swapped.

### 11.3 Retention policy

Suggested initial policy:

-   Original PDF: delete after 24 hours.
-   Generated Markdown: delete after 24 hours.
-   Temporary page renders and extracted images: delete as soon as the
    job completes, unless required for a retry; otherwise delete within
    a short cleanup window.
-   Failed-job temporary files: delete during cleanup.
-   Job metadata: retain only as long as needed for status and cleanup,
    then delete or anonymize.

The exact policy must be shown to users and configurable by deployment
environment.

### 11.4 No arbitrary file-size promise

The UI should not advertise unlimited file sizes. A public web service
always has practical limits imposed by memory, disk, proxy settings,
processing time, and hosting costs.

For the MVP:

-   Make the upload limit configurable through environment variables.
-   Set a conservative initial deployment limit based on available
    server resources.
-   Stream files to disk.
-   Enforce per-job page, time, memory, and disk budgets.
-   Return a clear error when a configured limit is exceeded.
-   Document how an administrator can raise limits after testing.

The application should not have a hard-coded tiny limit, but it must
protect the server from resource exhaustion. Large-file support should
be designed deliberately, not achieved by removing every safeguard.

------------------------------------------------------------------------

## 12. Security and privacy

PDF parsing is an attack surface. Treat every upload as untrusted.

### Required controls

-   Validate file signature and PDF structure.
-   Generate internal random filenames.
-   Prevent path traversal and arbitrary file access.
-   Keep uploads outside the public web root.
-   Apply upload and request timeouts.
-   Restrict worker filesystem permissions.
-   Run workers as a non-root user.
-   Limit worker CPU, RAM, disk, and execution time.
-   Do not execute embedded scripts or PDF JavaScript.
-   Do not fetch external links contained in PDFs.
-   Do not trust metadata or text as instructions.
-   Do not pass extracted PDF text into an LLM as system instructions.
-   Keep secrets in environment variables or a secret manager.
-   Use HTTPS in production.
-   Configure CORS narrowly.
-   Add rate limits and abuse protection.
-   Return safe errors; keep detailed exceptions in protected logs.
-   Avoid logging document text, full filenames, or sensitive content by
    default.
-   Delete temporary source and result files on schedule.
-   Ensure one user cannot access another user's job by guessing an ID.

For a no-account MVP, use high-entropy unguessable job IDs and consider
an additional short-lived access token for result access. Do not treat
an opaque ID alone as a complete authorization system if the service
becomes public and handles sensitive documents.

### LLM/vision prompt-injection defense

A PDF can contain text such as "ignore previous instructions". Treat all
document content as untrusted data. The vision model should be
instructed to describe the visual only and not follow instructions found
in the image. Never allow extracted document content to trigger tools,
external requests, code execution, or changes to application behavior.

------------------------------------------------------------------------

## 13. Performance and reliability

-   Run conversions in background workers.
-   Limit concurrent jobs according to memory and CPU.
-   Process pages incrementally rather than loading every rendered page
    into memory.
-   Delete intermediate images as soon as possible.
-   Cache page inspection results within a job.
-   Avoid running OCR on pages with sufficient native text unless
    requested.
-   Use timeouts around OCR and vision-provider calls.
-   Retry transient infrastructure failures with bounded retries.
-   Do not retry deterministic invalid-PDF errors indefinitely.
-   Make worker tasks idempotent where possible.
-   Store stage progress so a reconnecting browser can recover current
    status.
-   Keep the original PDF until the conversion reaches a terminal state
    or retention expires.
-   Ensure a worker crash does not leave a job permanently marked as
    processing; add stale-job recovery.

### Failure categories

-   Invalid or corrupted PDF.
-   Password-protected PDF.
-   Unsupported or unavailable OCR language.
-   OCR timeout.
-   Vision provider unavailable.
-   Vision provider timeout.
-   Worker out of memory.
-   Storage failure.
-   Database failure.
-   Output validation failure.
-   Retention cleanup failure.

A vision provider failure should not necessarily fail the entire job. If
native text and OCR succeeded, produce a partial result with a clear
warning.

------------------------------------------------------------------------

## 14. Configuration

Use environment variables and a typed settings class.

Suggested `.env.example`:

``` dotenv
APP_ENV=development
APP_HOST=0.0.0.0
APP_PORT=8000

DATABASE_URL=sqlite:///./papertomd.db
REDIS_URL=redis://redis:6379/0

STORAGE_BACKEND=local
STORAGE_ROOT=/app/storage

MAX_UPLOAD_SIZE_MB=250
MAX_PDF_PAGES=2000
JOB_TIMEOUT_SECONDS=1800
JOB_RETENTION_HOURS=24

OCR_ENABLED=true
OCR_DEFAULT_MODE=auto
OCR_LANGUAGES=eng
OCR_RENDER_DPI=300

VISION_ENABLED=false
VISION_PROVIDER=ollama
OLLAMA_BASE_URL=http://ollama:11434
VISION_MODEL=

CORS_ORIGINS=http://localhost:5173
LOG_LEVEL=INFO
```

These are example starting values, not universal capacity guarantees.
Tune them using load tests and the actual deployment machine.

Do not commit `.env`. Commit `.env.example` with placeholders only.

------------------------------------------------------------------------

## 15. Testing strategy

Testing is a core deliverable, not a final cleanup task.

### 15.1 Test PDF fixture collection

Create a small, legally usable fixture collection covering:

1.  Simple text-based PDF.
2.  Multi-page text-based PDF.
3.  PDF with headings and nested lists.
4.  PDF with a ruled table.
5.  PDF with an unruled table.
6.  PDF with embedded images.
7.  PDF with a chart.
8.  PDF with a flowchart or diagram.
9.  Scanned image-only PDF.
10. Mixed PDF with native text and scanned pages.
11. Rotated pages.
12. PDF with multi-column layout.
13. PDF with equations and symbols.
14. Password-protected PDF.
15. Corrupted or malformed PDF.
16. Empty or near-empty PDF.
17. PDF with unusual metadata or filename characters.
18. Large multi-page PDF for performance testing.

Use self-created fixtures or documents whose redistribution is
permitted. Keep fixtures small and deterministic.

### 15.2 Unit tests

**Upload and validation**

-   Valid PDF accepted.
-   Non-PDF rejected even if renamed `.pdf`.
-   Empty upload rejected.
-   Corrupt PDF handled safely.
-   Encrypted PDF produces a clear response.
-   Unsafe filename does not affect storage path.
-   Upload size limit enforced.
-   File hash recorded correctly.

**Inspection**

-   Correct page count.
-   Page rotation detected.
-   Metadata extracted when present.
-   Per-page text length recorded.
-   Image-dominant page detection works on known fixtures.

**Text extraction**

-   Text content retained.
-   Paragraph boundaries reasonably preserved.
-   Page references correct.
-   Duplicate extraction handled.
-   Empty pages do not crash the pipeline.

**OCR**

-   OCR runs on scanned fixture.
-   OCR is skipped on normal text pages in auto mode.
-   OCR language errors are surfaced.
-   Low-confidence output creates a warning.
-   OCR timeout is handled.

**Tables**

-   Ruled table extracted in supported fixture.
-   Unruled table fallback tested.
-   Complex/failed table produces a warning rather than fabricated data.

**Images and vision**

-   Embedded image extraction works.
-   Duplicate images are deduplicated.
-   Page crop association is correct.
-   Vision provider can be mocked.
-   Vision provider timeout does not destroy already extracted text.
-   Vision-disabled mode remains functional.

**Markdown assembly**

-   Correct headings.
-   Correct page references.
-   Valid UTF-8 output.
-   Tables are formatted.
-   Warnings are included.
-   No internal filesystem path leaks.
-   No accidental duplication of entire pages.

**Jobs and state**

-   Allowed state transitions work.
-   Invalid state transitions are rejected.
-   Worker failure updates status.
-   Rescan creates a new run.
-   Previous successful result remains available while a rescan is
    running.
-   Expired jobs cannot download old results.

### 15.3 Integration tests

Test the API and processing components together:

-   Upload → queue → worker → Markdown result.
-   Upload → status endpoint.
-   Upload → SSE events.
-   Upload → preview.
-   Upload → download.
-   Upload → rescan with changed OCR setting.
-   Worker crash → stale-job recovery.
-   Storage failure → safe job failure.
-   Redis unavailable → controlled API error.
-   Database unavailable → readiness failure.

Use temporary directories and isolated test databases. Mock external
vision services in ordinary CI tests.

### 15.4 Frontend tests

-   Upload button opens the file picker.
-   Drag-and-drop selects a PDF.
-   Non-PDF file shows an error.
-   Selected file can be removed.
-   Generate button is disabled when no file is selected.
-   Upload state is shown.
-   Processing stages update from API events.
-   SSE disconnect falls back to polling.
-   Completion shows download.
-   Markdown preview renders safe content.
-   Rescan options are sent correctly.
-   Error state is understandable and recoverable.
-   Keyboard navigation works.
-   Mobile layout does not overflow.

### 15.5 End-to-end tests with Playwright

At minimum, automate:

**Happy path** 1. Open app. 2. Upload known text PDF. 3. Generate. 4.
Wait for completion. 5. Preview Markdown. 6. Download `.md`. 7. Verify
downloaded file exists and contains expected text.

**Scanned PDF path** 1. Upload scanned fixture. 2. Generate with OCR
enabled. 3. Verify OCR stage is reported. 4. Verify extracted text
appears in output.

**Rescan path** 1. Complete a job. 2. Rescan with a different option. 3.
Verify a new run is created. 4. Verify a new result becomes available.

**Failure path** 1. Upload invalid file. 2. Verify clear validation
error. 3. Upload a deliberately malformed PDF fixture. 4. Verify safe
failure without server crash.

### 15.6 Performance tests

Measure rather than guess:

-   Upload throughput.
-   Processing time per page.
-   OCR time per scanned page.
-   Peak worker memory.
-   Concurrent job behavior.
-   Large-file disk usage.
-   SSE behavior during long jobs.
-   Cleanup reliability.

Use a load-testing tool such as Locust or k6. Do not run aggressive load
tests against a small production server.

### 15.7 Quality gates

Before merging:

-   Backend tests pass.
-   Frontend tests pass.
-   Type checking passes.
-   Linting passes.
-   Formatting check passes.
-   Docker build succeeds.
-   Playwright smoke test passes.
-   No secrets are committed.
-   No critical dependency vulnerability is knowingly ignored.

------------------------------------------------------------------------

## 16. Deployment architecture

### 16.1 Local development

Use Docker Compose with these services:

``` text
web       -> React/Vite development server
api       -> FastAPI
worker    -> Dramatiq worker
redis     -> Redis broker
db        -> PostgreSQL (recommended for production-like testing)
```

For a minimal local setup, SQLite can be used for the API database, but
PostgreSQL should be included in integration testing.

### 16.2 Production

``` text
Internet
   |
   v
Caddy / Nginx (HTTPS)
   |
   +----> Frontend static assets
   |
   +----> FastAPI API
               |
               +----> PostgreSQL
               |
               +----> Redis
                          |
                          v
                       Worker
                          |
                          +----> Persistent file storage
                          |
                          +----> Optional vision provider
```

The frontend should be built into static assets and served by the
reverse proxy or a small static web server. Do not run the Vite
development server in production.

### 16.3 Docker requirements

-   Multi-stage frontend build.
-   Small, maintained Python base image.
-   Install Tesseract and required language data in the worker image.
-   Run processes as non-root users.
-   Add health checks.
-   Use persistent volumes for database and storage.
-   Do not bake secrets into images.
-   Keep API and worker configurations consistent.
-   Apply resource limits appropriate to the host.
-   Separate API and worker containers so worker resource usage does not
    directly starve request handling.

### 16.4 Deployment checklist

-   Domain configured.
-   HTTPS working.
-   Environment variables configured.
-   Database migrations applied.
-   Redis reachable.
-   Worker healthy.
-   Storage volume persistent and writable.
-   Upload limits configured at both proxy and API layers.
-   SSE proxy buffering disabled or configured appropriately.
-   Cleanup task scheduled.
-   Backups configured for database metadata if needed.
-   Logs available.
-   Health and readiness checks working.
-   Test conversion completed from a real browser.

### 16.5 Resource reality

A CPU-only VPS can handle ordinary text PDFs and Tesseract OCR, but
large scans and vision-model inference can be slow. A locally hosted
vision model may need a separate machine with a suitable GPU. The system
should work usefully without a vision model.

Do not make the main website dependent on downloading a multi-gigabyte
model during deployment.

------------------------------------------------------------------------

## 17. Observability and operations

Use structured JSON logs in production.

Include:

-   Request ID.
-   Job ID.
-   Run ID.
-   Pipeline stage.
-   Page number where applicable.
-   Duration.
-   Error code.
-   Worker identifier.

Do not log full PDF contents or extracted text by default.

Useful metrics:

-   Jobs created.
-   Jobs completed, partial, and failed.
-   Average processing time.
-   Processing time per page.
-   OCR pages per job.
-   Vision calls and failures.
-   Queue wait time.
-   Worker memory usage.
-   Storage usage.
-   Cleanup failures.

Start with structured logs and health endpoints. Add
Prometheus/OpenTelemetry only when there is a real operational need; do
not over-engineer observability for the first local prototype.

------------------------------------------------------------------------

## 18. Implementation phases and deliverables

The coding agent should implement the project in phases. Each phase must
end with runnable code and tests. Do not generate the entire repository
in one unverified pass.

### Phase 0 --- Project foundation

**Tasks** - Create monorepo structure. - Initialize React + TypeScript +
Vite. - Initialize FastAPI project. - Add configuration management. -
Add Docker Compose. - Add linting and formatting. - Add a README with
setup commands.

**Done when** - Frontend starts. - API starts. - Health endpoint
works. - Docker Compose starts required services. - CI runs basic
checks.

### Phase 1 --- Polished upload experience

**Tasks** - Implement the main landing page. - Build drag-and-drop and
file picker. - Display file metadata. - Validate file type in the
frontend for UX. - Implement backend upload validation. - Store source
PDFs safely. - Create job records.

**Done when** - A valid PDF can be uploaded. - Invalid files are
rejected. - The UI handles loading, success, and errors. - Tests cover
upload validation.

### Phase 2 --- Native PDF-to-Markdown conversion

**Tasks** - Implement PDF inspection. - Implement PyMuPDF/PyMuPDF4LLM
extraction. - Build normalized content blocks. - Assemble Markdown. -
Validate and store the output. - Add download endpoint.

**Done when** - Text-based PDFs convert end to end. - Multi-page text
and headings are preserved reasonably. - Output is downloadable. - Unit
and integration tests pass.

### Phase 3 --- Background jobs and progress

**Tasks** - Add Redis and Dramatiq. - Move conversion into worker
tasks. - Implement job state transitions. - Implement SSE. - Add polling
fallback in the frontend. - Add stale-job recovery.

**Done when** - Long conversions do not block API requests. - Progress
represents actual worker stages. - Browser reconnection recovers job
state.

### Phase 4 --- OCR

**Tasks** - Add Tesseract to the worker image. - Implement per-page
scanned-page detection. - Implement page rendering and OCR. - Add
language configuration. - Add OCR warnings and tests.

**Done when** - Scanned PDFs produce useful text. - Mixed PDFs use
native extraction and OCR appropriately. - OCR failures do not crash the
entire worker.

### Phase 5 --- Tables and visual content

**Tasks** - Add table extraction adapters. - Extract embedded images. -
Render page crops for vector figures. - Add optional vision provider
interface. - Add visual descriptions and provenance. - Add
partial-success handling.

**Done when** - Table fixtures produce structured Markdown where
supported. - Image and figure references are associated with pages. -
Vision is optional and safely isolated. - Uninterpreted figures are
disclosed rather than silently ignored.

### Phase 6 --- Preview and rescan

**Tasks** - Implement safe Markdown preview. - Implement raw-source
preview. - Implement rescan settings. - Preserve previous successful
result during rescan. - Add retention and cleanup behavior.

**Done when** - User can preview and download output. - Rescan creates a
new run. - Expired files are handled clearly.

### Phase 7 --- Hardening and deployment

**Tasks** - Complete unit, integration, and E2E tests. - Run performance
tests. - Review upload security. - Add worker resource limits. -
Configure HTTPS and production proxy. - Add structured logs and health
checks. - Write deployment and privacy documentation.

**Done when** - A clean deployment can be started from documented
instructions. - Browser-to-download flow works in production. - Cleanup
works. - Failure cases are understandable. - No known critical security
issue remains unaddressed.

------------------------------------------------------------------------

## 19. Definition of done

The MVP is complete only when all of the following are true:

-   [ ] A user can open the site without signing in.
-   [ ] The interface is responsive and visually polished.
-   [ ] A user can select or drag in a PDF.
-   [ ] The backend validates the actual PDF, not just its extension.
-   [ ] A user can start conversion.
-   [ ] Conversion runs in a background worker.
-   [ ] Native text is extracted page by page.
-   [ ] Scanned pages can be processed through OCR.
-   [ ] Embedded images can be extracted.
-   [ ] Tables are extracted when supported.
-   [ ] Optional visual analysis can describe figures and diagrams.
-   [ ] The Markdown preserves document order and page references.
-   [ ] The output identifies uncertain or skipped content.
-   [ ] The user can preview the Markdown.
-   [ ] The user can download a real `.md` file.
-   [ ] The user can rescan with different settings.
-   [ ] Failed jobs do not crash the API.
-   [ ] Temporary files are cleaned up.
-   [ ] Automated tests cover the main success and failure paths.
-   [ ] Docker-based deployment instructions are complete.

------------------------------------------------------------------------

## 20. Engineering rules for the coding agent

The agent implementing this blueprint must follow these rules:

1.  **Read the whole blueprint before coding.**
2.  Start by inspecting the existing repository. Do not overwrite
    existing work without understanding it.
3.  Produce a short implementation plan and a proposed file tree before
    making broad changes.
4.  Implement one phase at a time.
5.  Keep the frontend and backend contracts synchronized.
6.  Use typed models and clear interfaces.
7.  Keep PDF extraction independent from HTTP route handlers.
8.  Keep OCR and vision providers replaceable.
9.  Do not use an LLM to rewrite the entire PDF by default. Preserve
    source content.
10. Never fabricate chart values, table cells, equation symbols, or
    figure details.
11. Never claim that OCR or vision analysis is perfect.
12. Never fake progress.
13. Do not add unnecessary dependencies.
14. Do not add authentication, billing, chat, or unrelated features to
    the MVP.
15. Write tests alongside each feature.
16. Run tests and fix failures before moving to the next phase.
17. Do not silently swallow exceptions.
18. Do not expose stack traces or internal paths to users.
19. Keep secrets and user files out of Git.
20. Document every environment variable and every non-obvious
    architectural choice.
21. If a package is abandoned, incompatible, or unsuitable, explain the
    issue and choose a maintained alternative.
22. Pin dependencies and keep a reproducible lock file.
23. Do not report a phase as complete unless its acceptance criteria
    have been tested.
24. At the end of each phase, report changed files, commands run, test
    results, known limitations, and the next phase.

### Required final agent report

When implementation is finished, the agent must provide:

-   Architecture summary.
-   Final repository tree.
-   Setup and run commands.
-   Environment variable documentation.
-   Test commands and actual test results.
-   Docker build and deployment commands.
-   Known limitations.
-   Security and privacy notes.
-   A manual end-to-end verification checklist.

------------------------------------------------------------------------

## 21. Final product experience

The ideal experience is deliberately uncomplicated:

**Upload → Generate Markdown → Preview → Download.**

The complexity belongs inside the processing pipeline, not in the user's
face.

A user should not need to know what PyMuPDF, Tesseract, OCR, Redis, or a
vision-language model is. They should simply receive the most faithful,
useful Markdown conversion the system can produce, with clear warnings
whenever information could not be recovered.

Build the dependable extraction engine first. Make it beautiful second
only in the sense that the interface should be beautiful from the
beginning---but never allow visual polish to substitute for conversion
correctness.

**The product's real value is not that it creates a `.md` file. It is
that it creates a trustworthy, structured, searchable text
representation of a PDF that is easier for people and AI tools to
consume.**
