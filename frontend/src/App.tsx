import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowDownToLine,
  Check,
  ChevronDown,
  Clipboard,
  FileText,
  LoaderCircle,
  RotateCcw,
  ShieldCheck,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { requestJson, type JobSnapshot } from "./api";
import MarkdownPreview from "./MarkdownPreview";
import { clearUploadSession, uploadFile } from "./upload";

const LAST_JOB_KEY = "pagemark.lastJob";
const PREVIOUS_JOB_KEY = "pagemark.previousJob";

interface CreatedJob {
  job_id: string;
  status: string;
}

interface Capabilities {
  visual_analysis_available: boolean;
  max_visual_pages: number;
}

interface PreviousResult {
  jobId: string;
  markdown: string;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function stageLabel(snapshot: JobSnapshot | null): string {
  if (!snapshot) return "Waiting for a PDF";
  if (snapshot.status === "queued") return "Queued for processing";
  if (snapshot.status === "completed" || snapshot.status === "partial")
    return "Ready to review";
  if (snapshot.status === "failed") return "Conversion stopped";
  if (snapshot.status === "cancelled") return "Conversion cancelled";
  if (snapshot.status === "expired") return "Files expired";
  const labels: Record<string, string> = {
    inspecting_document: "Inspecting document",
    extracting_text: "Extracting text",
    ocr: "Reading scanned pages",
    analyzing_visuals: "Interpreting diagrams and figures",
    processing_pages: "Processing pages",
    ready: "Preparing Markdown",
  };
  return labels[snapshot.stage] ?? "Processing document";
}

export default function App() {
  const fileInput = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [jobId, setJobId] = useState<string | null>(() =>
    sessionStorage.getItem(LAST_JOB_KEY),
  );
  const [snapshot, setSnapshot] = useState<JobSnapshot | null>(null);
  const [markdown, setMarkdown] = useState("");
  const [previousResult, setPreviousResult] = useState<PreviousResult | null>(
    null,
  );
  const [busy, setBusy] = useState(() =>
    Boolean(sessionStorage.getItem(LAST_JOB_KEY)),
  );
  const [uploadProgress, setUploadProgress] = useState(0);
  const [forceOcr, setForceOcr] = useState(false);
  const [analyzeVisuals, setAnalyzeVisuals] = useState(false);
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [rawView, setRawView] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);

  useEffect(() => {
    let active = true;
    void requestJson<Capabilities>("/api/v1/capabilities")
      .then((current) => {
        if (active) setCapabilities(current);
      })
      .catch((reason: unknown) => {
        if (active) {
          setError(
            reason instanceof Error
              ? reason.message
              : "Could not load conversion capabilities.",
          );
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const refreshJob = useCallback(async (id: string) => {
    const current = await requestJson<JobSnapshot>(`/api/v1/jobs/${id}`);
    setSnapshot(current);
    if (current.result_available) {
      const source = await fetch(`/api/v1/jobs/${id}/preview`, {
        credentials: "include",
      });
      if (!source.ok) throw new Error("The Markdown preview is not available.");
      setMarkdown(await source.text());
    }
    if (
      ["completed", "partial", "failed", "cancelled", "expired"].includes(
        current.status,
      )
    ) {
      setBusy(false);
      setAnalyzeVisuals(false);
    }
  }, []);

  useEffect(() => {
    if (!jobId) return;
    let active = true;
    const update = async () => {
      try {
        if (active) await refreshJob(jobId);
      } catch (reason) {
        if (active)
          setError(
            reason instanceof Error
              ? reason.message
              : "Could not recover this job.",
          );
      }
    };
    void update();
    const timer = window.setInterval(() => void update(), 2500);
    const events = new EventSource(`/api/v1/jobs/${jobId}/events`, {
      withCredentials: true,
    });
    const onProgress = (event: MessageEvent<string>) => {
      const next = JSON.parse(event.data) as JobSnapshot;
      setSnapshot(next);
      if (
        ["completed", "partial", "failed", "cancelled", "expired"].includes(
          next.status,
        )
      ) {
        void update();
        events.close();
      }
    };
    events.addEventListener("progress", onProgress as EventListener);
    events.addEventListener("completed", onProgress as EventListener);
    return () => {
      active = false;
      window.clearInterval(timer);
      events.close();
    };
  }, [jobId, refreshJob]);

  useEffect(() => {
    const previousId = sessionStorage.getItem(PREVIOUS_JOB_KEY);
    if (!previousId || previousResult) return;
    let active = true;
    void fetch(`/api/v1/jobs/${previousId}/preview`, {
      credentials: "include",
    })
      .then(async (response) => {
        if (!response.ok) return;
        const previousMarkdown = await response.text();
        if (active)
          setPreviousResult({ jobId: previousId, markdown: previousMarkdown });
      })
      .catch((reason: unknown) => {
        if (active) {
          setError(
            reason instanceof Error
              ? reason.message
              : "Could not recover the previous result.",
          );
        }
      });
    return () => {
      active = false;
    };
  }, [previousResult]);

  const startConversion = async (selected: File) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    setMarkdown("");
    setSnapshot(null);
    setUploadProgress(0);
    try {
      const uploadId = await uploadFile(selected, setUploadProgress);
      const created = await requestJson<CreatedJob>("/api/v1/jobs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          upload_id: uploadId,
          force_ocr: forceOcr,
          analyze_visuals: analyzeVisuals,
        }),
      });
      clearUploadSession(selected);
      sessionStorage.setItem(LAST_JOB_KEY, created.job_id);
      setJobId(created.job_id);
      setSnapshot({
        job_id: created.job_id,
        status: "queued",
        stage: created.status,
        pages_total: null,
        pages_completed: 0,
        warnings: [],
        result_available: false,
      });
    } catch (reason) {
      setBusy(false);
      setError(
        reason instanceof Error
          ? reason.message
          : "The upload could not be completed.",
      );
    }
  };

  const chooseFile = (selected: File | undefined) => {
    if (!selected) return;
    if (
      selected.type !== "application/pdf" &&
      !selected.name.toLowerCase().endsWith(".pdf")
    ) {
      setError("Choose a PDF document to continue.");
      return;
    }
    setError(null);
    setNotice(null);
    setFile(selected);
    setAnalyzeVisuals(false);
    setSnapshot(null);
    setJobId(null);
    setMarkdown("");
    setPreviousResult(null);
    if (fileInput.current) fileInput.current.value = "";
    sessionStorage.removeItem(LAST_JOB_KEY);
    sessionStorage.removeItem(PREVIOUS_JOB_KEY);
  };

  const handleDownload = async (downloadJobId = jobId) => {
    if (!downloadJobId) return;
    try {
      const response = await fetch(`/api/v1/jobs/${downloadJobId}/result`, {
        credentials: "include",
      });
      if (!response.ok)
        throw new Error("The Markdown download is not available.");
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `${file?.name.replace(/\.pdf$/i, "") ?? "document"}.md`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Download failed.");
    }
  };

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(markdown);
      setNotice("Markdown copied to clipboard.");
    } catch {
      setError("Clipboard access was denied by the browser.");
    }
  };

  const cancelJob = async () => {
    if (!jobId) return;
    try {
      await requestJson(`/api/v1/jobs/${jobId}/cancel`, { method: "POST" });
      await refreshJob(jobId);
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Could not cancel this job.",
      );
    }
  };

  const deleteJob = async () => {
    if (!jobId) return;
    try {
      const jobsToDelete = [
        jobId,
        ...(previousResult ? [previousResult.jobId] : []),
      ];
      await Promise.all(
        jobsToDelete.map((id) =>
          requestJson(`/api/v1/jobs/${id}`, { method: "DELETE" }),
        ),
      );
      setJobId(null);
      setSnapshot(null);
      setMarkdown("");
      setPreviousResult(null);
      setFile(null);
      setBusy(false);
      sessionStorage.removeItem(LAST_JOB_KEY);
      sessionStorage.removeItem(PREVIOUS_JOB_KEY);
      setNotice("Job files deleted.");
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "Could not delete these files.",
      );
    }
  };

  const rescan = async () => {
    if (!jobId) return;
    try {
      const created = await requestJson<CreatedJob>(
        `/api/v1/jobs/${jobId}/rescan`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            force_ocr: forceOcr,
            analyze_visuals: analyzeVisuals,
          }),
        },
      );
      setPreviousResult({ jobId, markdown });
      sessionStorage.setItem(PREVIOUS_JOB_KEY, jobId);
      sessionStorage.setItem(LAST_JOB_KEY, created.job_id);
      setJobId(created.job_id);
      setBusy(true);
      setError(null);
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "Could not rescan this document.",
      );
    }
  };

  const newConversion = () => {
    setFile(null);
    setJobId(null);
    setSnapshot(null);
    setMarkdown("");
    setPreviousResult(null);
    setBusy(false);
    setError(null);
    setNotice(null);
    sessionStorage.removeItem(LAST_JOB_KEY);
    sessionStorage.removeItem(PREVIOUS_JOB_KEY);
  };

  const isActive =
    busy || snapshot?.status === "queued" || snapshot?.status === "processing";

  return (
    <main className="shell">
      <header className="masthead">
        <a className="wordmark" href="/" aria-label="Pagemark home">
          <span className="wordmark-mark" aria-hidden="true">
            <span />
            <span />
            <span />
          </span>
          PAGEMARK
        </a>
        <nav aria-label="Project information">
          <a href="https://github.com/FardinAhmed-ScriptedSoul/Pagemark-/blob/dev/docs/privacy.md">
            Privacy
          </a>
          <span className="nav-divider" aria-hidden="true">
            /
          </span>
          <span className="build-mark">LOCAL PROCESSING · 01</span>
        </nav>
      </header>

      <section className="intro" aria-labelledby="page-title">
        <p className="eyebrow">DOCUMENT TOOL / 001</p>
        <h1 id="page-title">Make the page readable.</h1>
        <p className="intro-copy">
          Turn a PDF into structured Markdown, with source-page markers and
          clear notes where text could not be recovered.
        </p>
      </section>

      {(!jobId ||
        snapshot?.status === "failed" ||
        snapshot?.status === "cancelled" ||
        snapshot?.status === "expired") && (
        <section className="upload-panel" aria-label="PDF conversion">
          <div
            className={`drop-zone${dragOver ? " is-dragging" : ""}`}
            onDragOver={(event) => {
              event.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(event) => {
              event.preventDefault();
              setDragOver(false);
              chooseFile(event.dataTransfer.files[0]);
            }}
          >
            <div className="drop-icon">
              <Upload size={20} strokeWidth={1.7} />
            </div>
            <div className="drop-copy">
              <strong>Drop a PDF here</strong>
              <span>or choose a file from your device</span>
            </div>
            <button
              className="button button-quiet"
              onClick={() => fileInput.current?.click()}
            >
              Choose file
            </button>
            <input
              ref={fileInput}
              className="visually-hidden"
              type="file"
              accept="application/pdf,.pdf"
              onChange={(event) => chooseFile(event.target.files?.[0])}
              aria-label="Choose a PDF file"
            />
            <p className="drop-limit">
              PDF DOCUMENTS · UPLOAD LIMIT CONFIGURED BY SERVER
            </p>
          </div>

          {file && (
            <div className="selected-file">
              <FileText size={18} aria-hidden="true" />
              <span className="file-name">{file.name}</span>
              <span className="file-size">{formatBytes(file.size)}</span>
              <button
                className="icon-button"
                onClick={() => setFile(null)}
                aria-label="Remove selected file"
                disabled={busy}
              >
                <X size={16} />
              </button>
            </div>
          )}

          {!snapshot && jobId && (
            <div className="notice-row" role="status">
              <LoaderCircle className="spin" size={16} /> Recovering the saved
              job status…
            </div>
          )}

          <details className="options">
            <summary>
              Conversion options <ChevronDown size={15} aria-hidden="true" />
            </summary>
            <label className="check-row">
              <input
                type="checkbox"
                checked={forceOcr}
                onChange={(event) => setForceOcr(event.target.checked)}
              />
              <span>Run OCR on every page</span>
            </label>
            <label className="check-row">
              <input
                type="checkbox"
                checked={analyzeVisuals}
                disabled={!capabilities?.visual_analysis_available}
                onChange={(event) => setAnalyzeVisuals(event.target.checked)}
              />
              <span>Interpret diagrams and charts</span>
            </label>
            <p className="option-note">
              {capabilities?.visual_analysis_available
                ? `When checked, page images and extracted text are sent to the configured endpoint (up to ${capabilities.max_visual_pages} pages). Remote endpoints receive document content. Descriptions and Mermaid are best-effort; verify them against the PDF.`
                : "Unavailable until a vision-compatible endpoint and model are configured."}
            </p>
          </details>

          {busy && !snapshot && (
            <div className="upload-progress" aria-live="polite">
              <div className="status-line">
                <LoaderCircle className="spin" size={17} aria-hidden="true" />
                <span>Uploading document</span>
                <span className="status-mono">
                  {file
                    ? `${Math.round((uploadProgress / file.size) * 100)}%`
                    : ""}
                </span>
              </div>
              <progress
                value={uploadProgress}
                max={file?.size ?? 1}
                aria-label="Upload progress"
              />
            </div>
          )}

          <button
            className="button button-primary generate-button"
            disabled={!file || busy}
            onClick={() => file && void startConversion(file)}
          >
            {busy ? (
              <LoaderCircle className="spin" size={17} />
            ) : (
              <FileText size={17} />
            )}
            {busy ? "Uploading…" : "Generate Markdown"}
          </button>
          {jobId &&
            (snapshot?.status === "failed" ||
              snapshot?.status === "cancelled") && (
              <div className="failed-job-actions">
                <p role="status">
                  {snapshot.status === "failed"
                    ? `Conversion failed${snapshot.warnings.length ? `: ${snapshot.warnings.join(" · ")}` : "."}`
                    : "The conversion was cancelled."}
                </p>
                <button
                  className="button button-quiet"
                  onClick={() => void deleteJob()}
                >
                  <Trash2 size={15} /> Delete uploaded files now
                </button>
              </div>
            )}
        </section>
      )}

      {snapshot &&
        snapshot.status !== "failed" &&
        snapshot.status !== "cancelled" && (
          <section className="job-panel" aria-label="Conversion status">
            <div className="job-heading">
              <div>
                <p className="eyebrow">
                  JOB / {snapshot.job_id.slice(0, 8).toUpperCase()}
                </p>
                <h2>{file?.name ?? "PDF conversion"}</h2>
              </div>
              {isActive ? (
                <span className="state-pill is-running">
                  <LoaderCircle className="spin" size={14} /> ACTIVE
                </span>
              ) : snapshot.status === "completed" ||
                snapshot.status === "partial" ? (
                <span className="state-pill is-ready">
                  <Check size={14} />{" "}
                  {snapshot.status === "partial" ? "PARTIAL" : "READY"}
                </span>
              ) : (
                <span className="state-pill">
                  {snapshot.status.toUpperCase()}
                </span>
              )}
            </div>

            <div className="progress-block" aria-live="polite">
              <div className="status-line">
                <span>{stageLabel(snapshot)}</span>
                {snapshot.pages_total !== null && (
                  <span className="status-mono">
                    {snapshot.pages_completed} / {snapshot.pages_total} PAGES
                  </span>
                )}
              </div>
              <div
                className={`progress-track${isActive ? " is-indeterminate" : ""}`}
                role="progressbar"
                aria-label="Document processing progress"
                aria-valuemin={0}
                aria-valuemax={snapshot.pages_total ?? 1}
                aria-valuenow={snapshot.pages_completed}
              >
                <span
                  style={{
                    width: snapshot.pages_total
                      ? `${Math.min(100, (snapshot.pages_completed / snapshot.pages_total) * 100)}%`
                      : "12%",
                  }}
                />
              </div>
            </div>

            {snapshot.warnings.length > 0 && (
              <div className="warning-list" role="status">
                <AlertTriangle size={16} aria-hidden="true" />
                <div>
                  <strong>Review recommended</strong>
                  <p>{snapshot.warnings.join(" · ")}</p>
                </div>
              </div>
            )}

            {isActive && (
              <button
                className="button button-quiet cancel-button"
                onClick={() => void cancelJob()}
              >
                Cancel after current page
              </button>
            )}
            <button
              className="button button-quiet job-delete-button"
              onClick={() => void deleteJob()}
            >
              <Trash2 size={15} /> Delete my files now
            </button>
          </section>
        )}

      {snapshot?.result_available && (
        <section className="result-panel" aria-label="Markdown result">
          <div className="result-toolbar">
            <div>
              <p className="eyebrow">OUTPUT / MARKDOWN</p>
              <h2>Conversion notes included</h2>
            </div>
            <div className="result-actions">
              <button
                className="button button-quiet"
                onClick={() => void handleCopy()}
              >
                <Clipboard size={15} /> Copy
              </button>
              <button
                className="button button-primary"
                onClick={() => void handleDownload()}
              >
                <ArrowDownToLine size={16} /> Download .md
              </button>
            </div>
          </div>
          <div className="preview-controls">
            <button
              className={rawView ? "view-tab is-selected" : "view-tab"}
              onClick={() => setRawView(true)}
              aria-pressed={rawView}
            >
              Source
            </button>
            <button
              className={!rawView ? "view-tab is-selected" : "view-tab"}
              onClick={() => setRawView(false)}
              aria-pressed={!rawView}
            >
              Preview
            </button>
            <span>
              {markdown.split(/\s+/).filter(Boolean).length.toLocaleString()}{" "}
              WORDS
            </span>
          </div>
          <article
            className={rawView ? "markdown-body is-raw" : "markdown-body"}
          >
            <MarkdownPreview markdown={markdown} raw={rawView} />
          </article>
          <div className="result-footer">
            <label className="check-row">
              <input
                type="checkbox"
                checked={forceOcr}
                onChange={(event) => setForceOcr(event.target.checked)}
              />
              <span>Use OCR for rescan</span>
            </label>
            {capabilities?.visual_analysis_available && (
              <>
                <label className="check-row">
                  <input
                    type="checkbox"
                    checked={analyzeVisuals}
                    onChange={(event) =>
                      setAnalyzeVisuals(event.target.checked)
                    }
                  />
                  <span>Re-interpret diagrams on rescan</span>
                </label>
                <p className="option-note result-option-note">
                  When checked, page images and extracted text are sent to the
                  configured endpoint (up to {capabilities.max_visual_pages}{" "}
                  pages). Remote endpoints receive document content; verify
                  descriptions and Mermaid against the PDF.
                </p>
              </>
            )}
            <button
              className="button button-quiet"
              onClick={() => void rescan()}
            >
              <RotateCcw size={15} /> Rescan
            </button>
            <button className="button button-quiet" onClick={newConversion}>
              <Upload size={15} /> New conversion
            </button>
          </div>
        </section>
      )}

      {snapshot?.status === "expired" && (
        <div className="notice-row">
          <AlertTriangle size={16} /> This result has expired. Select the PDF
          again to run a new conversion.
        </div>
      )}

      {previousResult && !snapshot?.result_available && (
        <div className="previous-result">
          <span>
            Previous Markdown remains available while this run is processing.
          </span>
          <button
            className="button button-quiet"
            onClick={() => void handleDownload(previousResult.jobId)}
          >
            <ArrowDownToLine size={15} /> Download previous
          </button>
          <button
            className="button button-quiet"
            onClick={() => void deleteJob()}
          >
            <Trash2 size={15} /> Delete files
          </button>
        </div>
      )}

      {error && (
        <div className="message message-error" role="alert">
          <AlertTriangle size={17} />
          <span>{error}</span>
          <button
            className="icon-button"
            onClick={() => setError(null)}
            aria-label="Dismiss error"
          >
            <X size={15} />
          </button>
        </div>
      )}
      {notice && (
        <div className="message message-notice" role="status">
          <ShieldCheck size={17} />
          <span>{notice}</span>
          {jobId && (
            <button
              className="icon-button"
              onClick={() => void deleteJob()}
              aria-label="Delete job"
            >
              <Trash2 size={15} />
            </button>
          )}
        </div>
      )}

      <footer className="footer">
        <p>
          <ShieldCheck size={15} aria-hidden="true" /> Files are stored
          privately and deleted after 24 hours.
        </p>
        <span>TEXT FIRST · NO REMOTE AI BY DEFAULT</span>
      </footer>
    </main>
  );
}
