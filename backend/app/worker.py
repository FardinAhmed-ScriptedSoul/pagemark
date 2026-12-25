from __future__ import annotations

import json
import logging
import os
import shutil
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pymupdf

from app.config import Settings, get_settings
from app.db import connect, initialize
from app.pipeline import (
    PageResult,
    assemble_markdown,
    extract_page,
    options_from_json,
    page_has_visual_content,
    utc_now,
    validate_markdown,
)
from app.vision import (
    VisionError,
    analyze_visual_page,
    format_visual_analysis,
)

logger = logging.getLogger("pagemark.worker")


def _job_directory(settings: Settings, job_id: str) -> Path:
    return settings.data_dir / "jobs" / job_id


def _set_stage(settings: Settings, job_id: str, stage: str) -> None:
    with connect(settings) as connection:
        connection.execute(
            "UPDATE jobs SET stage = ?, heartbeat_at = ?, updated_at = ? WHERE id = ?",
            (stage, utc_now(), utc_now(), job_id),
        )


def recover_stale_jobs(settings: Settings, stale_after_seconds: int = 120) -> None:
    cutoff = (datetime.now(UTC) - timedelta(seconds=stale_after_seconds)).isoformat()
    now = utc_now()
    with connect(settings) as connection:
        connection.execute(
            """
            UPDATE jobs
               SET status = CASE WHEN attempt_count < ? THEN 'queued' ELSE 'failed' END,
                   stage = CASE WHEN attempt_count < ? THEN 'queued' ELSE 'worker_lost' END,
                   warnings_json = CASE
                       WHEN attempt_count < ? THEN warnings_json
                       ELSE '["WORKER_LOST"]'
                   END,
                   updated_at = ?, heartbeat_at = NULL
             WHERE status = 'processing'
               AND (heartbeat_at IS NULL OR heartbeat_at < ?)
            """,
            (
                settings.max_job_attempts,
                settings.max_job_attempts,
                settings.max_job_attempts,
                now,
                cutoff,
            ),
        )


def claim_next_job(settings: Settings) -> dict[str, object] | None:
    with connect(settings) as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT id FROM jobs WHERE status = 'queued' ORDER BY created_at LIMIT 1"
        ).fetchone()
        if row is None:
            return None
        job_id = str(row["id"])
        updated = connection.execute(
            """
            UPDATE jobs
               SET status = 'processing', stage = 'inspecting_document',
                   attempt_count = attempt_count + 1, heartbeat_at = ?, updated_at = ?
             WHERE id = ? AND status = 'queued'
            """,
            (utc_now(), utc_now(), job_id),
        )
        if updated.rowcount != 1:
            return None
        job = connection.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        connection.commit()
        return dict(job) if job else None


def _cancel_requested(settings: Settings, job_id: str) -> bool:
    with connect(settings) as connection:
        row = connection.execute(
            "SELECT cancel_requested FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
        return bool(row and row["cancel_requested"])


def process_job(settings: Settings, job_id: str) -> None:
    with connect(settings) as connection:
        job = connection.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if job is None:
            raise LookupError("Job no longer exists")
        filename = str(job["original_filename"])
        options = options_from_json(str(job["options_json"]))
        attempt = int(job["attempt_count"])

    deadline = time.monotonic() + settings.job_timeout_seconds
    job_dir = _job_directory(settings, job_id)
    source = job_dir / "source.pdf"
    result_path = job_dir / "result.md"
    if not source.is_file():
        raise FileNotFoundError("Job source file is missing")

    with pymupdf.open(source) as document:
        if document.needs_pass:
            raise ValueError("Encrypted PDFs are not supported")
        page_count = document.page_count
        if page_count < 1 or page_count > settings.max_pdf_pages:
            raise ValueError("PDF page count is outside the configured limit")
        with connect(settings) as connection:
            connection.execute(
                "UPDATE jobs SET page_count = ?, heartbeat_at = ?, updated_at = ? WHERE id = ?",
                (page_count, utc_now(), utc_now(), job_id),
            )

        analyze_visuals = bool(options.get("analyze_visuals", False))
        with connect(settings) as connection:
            vision_pages_analyzed = connection.execute(
                "SELECT COUNT(*) AS count FROM pages WHERE job_id = ? AND method LIKE '%+vision'",
                (job_id,),
            ).fetchone()["count"]

        for page_number in range(page_count):
            if time.monotonic() >= deadline:
                raise TimeoutError("Conversion exceeded the configured job time limit")
            if _cancel_requested(settings, job_id):
                with connect(settings) as connection:
                    connection.execute(
                        """
                        UPDATE jobs SET status = 'cancelled', stage = 'cancelled', updated_at = ?
                         WHERE id = ?
                        """,
                        (utc_now(), job_id),
                    )
                return
            with connect(settings) as connection:
                previous = connection.execute(
                    """
                    SELECT status FROM pages
                     WHERE job_id = ? AND page_number = ?
                    """,
                    (job_id, page_number + 1),
                ).fetchone()
                if previous and previous["status"] == "completed":
                    continue

            def update_stage(stage: str) -> None:
                _set_stage(settings, job_id, stage)

            result = extract_page(
                document,
                page_number,
                settings,
                options,
                stage_callback=update_stage,
            )
            page = document.load_page(page_number)
            if analyze_visuals and page_has_visual_content(page):
                if int(vision_pages_analyzed) >= settings.max_vision_pages:
                    result = PageResult(
                        result.markdown,
                        result.method,
                        (*result.warnings, "VISION_PAGE_LIMIT"),
                    )
                else:
                    _set_stage(settings, job_id, "analyzing_visuals")
                    try:
                        visual_analysis = analyze_visual_page(
                            page,
                            result.markdown,
                            settings,
                        )
                    except VisionError:
                        result = PageResult(
                            result.markdown,
                            result.method,
                            (*result.warnings, "VISION_FAILED"),
                        )
                    else:
                        warnings = tuple(
                            warning
                            for warning in result.warnings
                            if warning != "VISUAL_NOT_INTERPRETED"
                        )
                        result = PageResult(
                            "\n\n".join(
                                part
                                for part in (
                                    result.markdown,
                                    format_visual_analysis(visual_analysis, page_number + 1),
                                )
                                if part
                            ),
                            f"{result.method}+vision",
                            (*warnings, *visual_analysis.warnings),
                        )
                        vision_pages_analyzed += 1
            with connect(settings) as connection:
                connection.execute(
                    """
                    INSERT INTO pages
                        (job_id, page_number, status, method, markdown, warnings_json, updated_at)
                    VALUES (?, ?, 'completed', ?, ?, ?, ?)
                    ON CONFLICT(job_id, page_number) DO UPDATE SET
                        status = 'completed', method = excluded.method,
                        markdown = excluded.markdown, warnings_json = excluded.warnings_json,
                        updated_at = excluded.updated_at
                    """,
                    (
                        job_id,
                        page_number + 1,
                        result.method,
                        result.markdown,
                        json.dumps(result.warnings),
                        utc_now(),
                    ),
                )
                completed = connection.execute(
                    "SELECT COUNT(*) AS count FROM pages WHERE job_id = ? AND status = 'completed'",
                    (job_id,),
                ).fetchone()["count"]
                connection.execute(
                    """
                    UPDATE jobs SET pages_completed = ?, stage = 'processing_pages',
                           heartbeat_at = ?, updated_at = ?
                     WHERE id = ?
                    """,
                    (completed, utc_now(), utc_now(), job_id),
                )

    if _cancel_requested(settings, job_id):
        with connect(settings) as connection:
            connection.execute(
                """
                UPDATE jobs SET status = 'cancelled', stage = 'cancelled',
                       updated_at = ? WHERE id = ?
                """,
                (utc_now(), job_id),
            )
        return

    with connect(settings) as connection:
        rows = connection.execute(
            """
            SELECT page_number, markdown, method, warnings_json
              FROM pages WHERE job_id = ? ORDER BY page_number
            """,
            (job_id,),
        ).fetchall()
    if len(rows) != page_count:
        raise ValueError("Not every source page has a persisted extraction result")

    page_content = [
        (
            int(row["page_number"]),
            str(row["markdown"]),
            str(row["method"]),
            json.loads(str(row["warnings_json"])),
        )
        for row in rows
    ]
    markdown = assemble_markdown(filename, page_content)
    validate_markdown(markdown, page_count)
    temporary = result_path.with_suffix(".md.tmp")
    temporary.write_text(markdown, encoding="utf-8")
    os.replace(temporary, result_path)
    warnings = sorted(
        {warning for _, _, _, page_warnings in page_content for warning in page_warnings}
    )
    final_status = "partial" if warnings else "completed"
    with connect(settings) as connection:
        connection.execute(
            """
            UPDATE jobs
               SET status = ?, stage = ?, result_path = ?, warnings_json = ?,
                   pages_completed = ?, heartbeat_at = NULL, updated_at = ?
             WHERE id = ?
            """,
            (
                final_status,
                "ready",
                str(result_path),
                json.dumps(warnings),
                page_count,
                utc_now(),
                job_id,
            ),
        )
    logger.info(
        "job_completed",
        extra={"job_id": job_id, "pages": page_count, "status": final_status, "attempt": attempt},
    )


def process_one(settings: Settings) -> bool:
    recover_stale_jobs(settings)
    job = claim_next_job(settings)
    if job is None:
        return False
    job_id = str(job["id"])
    try:
        process_job(settings, job_id)
    except Exception as error:
        logger.exception(
            "job_failed",
            extra={"job_id": job_id, "error_type": type(error).__name__},
        )
        with connect(settings) as connection:
            connection.execute(
                """
                UPDATE jobs SET status = 'failed', stage = 'failed',
                       warnings_json = ?, heartbeat_at = NULL, updated_at = ?
                 WHERE id = ? AND status = 'processing'
                """,
                (json.dumps([type(error).__name__]), utc_now(), job_id),
            )
    return True


def cleanup_expired(settings: Settings) -> None:
    now = utc_now()
    with connect(settings) as connection:
        jobs = connection.execute(
            """
            SELECT id FROM jobs
             WHERE expires_at <= ? AND status NOT IN ('expired', 'processing')
            """,
            (now,),
        ).fetchall()
        uploads = connection.execute(
            "SELECT id FROM uploads WHERE expires_at <= ?", (now,)
        ).fetchall()
        for row in jobs:
            job_dir = _job_directory(settings, str(row["id"]))
            if job_dir.exists():
                shutil.rmtree(job_dir)
            connection.execute("DELETE FROM pages WHERE job_id = ?", (row["id"],))
            connection.execute(
                """
                UPDATE jobs SET status = 'expired', stage = 'expired', original_filename = '',
                       page_count = NULL, pages_completed = 0, options_json = '{}',
                       warnings_json = '[]', result_path = NULL, updated_at = ?
                 WHERE id = ?
                """,
                (now, row["id"]),
            )
        for row in uploads:
            upload_dir = settings.data_dir / "uploads" / str(row["id"])
            if upload_dir.exists():
                shutil.rmtree(upload_dir)
            connection.execute("DELETE FROM uploads WHERE id = ?", (row["id"],))
    if jobs:
        with connect(settings) as connection:
            checkpoint = connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            if checkpoint and checkpoint[0]:
                logger.warning("retention_wal_checkpoint_busy")


def run() -> None:
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    settings = get_settings()
    initialize(settings)
    logger.info("worker_started")
    last_cleanup = 0.0
    while True:
        worked = process_one(settings)
        if time.monotonic() - last_cleanup > 300:
            cleanup_expired(settings)
            last_cleanup = time.monotonic()
        if not worked:
            time.sleep(1)


if __name__ == "__main__":
    run()
