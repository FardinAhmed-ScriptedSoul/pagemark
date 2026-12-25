import json
from pathlib import Path
from unittest.mock import patch

import pymupdf

from app.config import Settings
from app.db import connect, initialize
from app.pipeline import utc_now
from app.vision import VisionError, VisualAnalysis
from app.worker import cleanup_expired, process_one, recover_stale_jobs


def test_expiration_removes_page_text_and_files(tmp_path):
    settings = Settings(data_dir=tmp_path)
    initialize(settings)
    job_id = "expire-test"
    job_dir = tmp_path / "jobs" / job_id
    job_dir.mkdir(parents=True)
    source = job_dir / "source.pdf"
    result = job_dir / "result.md"
    source.write_bytes(b"private pdf bytes")
    result.write_text("private extracted text", encoding="utf-8")
    with connect(settings) as connection:
        connection.execute(
            """
            INSERT INTO jobs
                (id, owner_hash, original_filename, status, stage, page_count,
                 pages_completed, options_json, warnings_json, result_path,
                 created_at, updated_at, expires_at)
            VALUES (?, ?, ?, 'completed', 'ready', 1, 1, '{}', '[]', ?, ?, ?, ?)
            """,
            (job_id, "owner-hash", "private.pdf", str(result), utc_now(), utc_now(), "2000-01-01"),
        )
        connection.execute(
            """
            INSERT INTO pages
                (job_id, page_number, status, method, markdown, warnings_json, updated_at)
            VALUES (?, 1, 'completed', 'native', 'private extracted text', '[]', ?)
            """,
            (job_id, utc_now()),
        )

    cleanup_expired(settings)

    with connect(settings) as connection:
        job = connection.execute(
            "SELECT status, original_filename, page_count, result_path FROM jobs WHERE id = ?",
            (job_id,),
        ).fetchone()
        page_count = connection.execute(
            "SELECT COUNT(*) FROM pages WHERE job_id = ?", (job_id,)
        ).fetchone()[0]
    assert tuple(job) == ("expired", "", None, None)
    assert page_count == 0
    assert not job_dir.exists()

    with connect(settings) as connection:
        expired = connection.execute(
            "SELECT status, original_filename FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
    assert tuple(expired) == ("expired", "")


def test_worker_persists_validated_markdown_and_terminal_state(tmp_path):
    import pymupdf

    settings = Settings(data_dir=tmp_path)
    initialize(settings)
    job_id = "worker-test"
    job_dir = tmp_path / "jobs" / job_id
    job_dir.mkdir(parents=True)
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((72, 72), "Durable page output survives the worker.")
        document.save(job_dir / "source.pdf")
    now = utc_now()
    with connect(settings) as connection:
        connection.execute(
            """
            INSERT INTO jobs
                (id, owner_hash, original_filename, status, stage, options_json,
                 created_at, updated_at, expires_at)
            VALUES (?, ?, ?, 'queued', 'queued', ?, ?, ?, ?)
            """,
            (job_id, "owner-hash", "source.pdf", json.dumps({}), now, now, "2999-01-01"),
        )

    assert process_one(settings) is True
    with connect(settings) as connection:
        job = connection.execute(
            "SELECT status, pages_completed, result_path FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
    assert job["status"] == "completed"
    assert job["pages_completed"] == 1
    assert "<!-- page 1 -->" in (job_dir / "result.md").read_text(encoding="utf-8")


def test_stale_worker_jobs_are_requeued_then_failed_after_attempt_limit(tmp_path):
    settings = Settings(data_dir=tmp_path, max_job_attempts=2)
    initialize(settings)
    now = utc_now()
    with connect(settings) as connection:
        for job_id, attempt in [("retry-job", 1), ("lost-job", 2)]:
            connection.execute(
                """
                INSERT INTO jobs
                    (id, owner_hash, original_filename, status, stage, options_json,
                     attempt_count, heartbeat_at, created_at, updated_at, expires_at)
                VALUES (?, 'owner', 'doc.pdf', 'processing', 'ocr', '{}', ?, ?, ?, ?, ?)
                """,
                (job_id, attempt, "2000-01-01T00:00:00+00:00", now, now, "2999-01-01"),
            )

    recover_stale_jobs(settings, stale_after_seconds=1)

    with connect(settings) as connection:
        rows = connection.execute(
            "SELECT id, status, stage, warnings_json FROM jobs ORDER BY id"
        ).fetchall()
    assert rows[0]["id"] == "lost-job"
    assert rows[0]["status"] == "failed"
    assert json.loads(rows[0]["warnings_json"]) == ["WORKER_LOST"]
    assert rows[1]["id"] == "retry-job"
    assert rows[1]["status"] == "queued"
    assert rows[1]["stage"] == "queued"


def _enqueue_visual_job(
    settings: Settings, page_count: int = 1, analyze_visuals: bool = True
) -> str:
    initialize(settings)
    job_id = "visual-test"
    job_dir = settings.data_dir / "jobs" / job_id
    job_dir.mkdir(parents=True)
    with pymupdf.open() as document:
        for _ in range(page_count):
            page = document.new_page()
            page.draw_rect(pymupdf.Rect(40, 40, 140, 100))
            page.insert_text(
                (40, 150),
                "Local labels and recovered text remain available for comparison.",
            )
        document.save(job_dir / "source.pdf")
    now = utc_now()
    with connect(settings) as connection:
        connection.execute(
            """
            INSERT INTO jobs
                (id, owner_hash, original_filename, status, stage, options_json,
                 created_at, updated_at, expires_at)
            VALUES (?, ?, ?, 'queued', 'queued', ?, ?, ?, ?)
            """,
            (
                job_id,
                "owner-hash",
                "visual.pdf",
                json.dumps({"analyze_visuals": analyze_visuals}),
                now,
                now,
                "2999-01-01",
            ),
        )
    return job_id


def test_worker_adds_visual_interpretation_and_enforces_page_cap(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        min_free_disk_bytes=0,
        vision_api_base_url="http://vision.local/v1",
        vision_model="test-vision",
        max_vision_pages=1,
    )
    job_id = _enqueue_visual_job(settings, page_count=2)
    analysis = VisualAnalysis(
        figure_type="flowchart",
        summary="A process leads to a decision.",
        labels=("Process", "Decision"),
        relationships=("Process leads to Decision",),
        mermaid="flowchart LR\n  A[Process] --> B{Decision}",
    )
    with patch("app.worker.analyze_visual_page", return_value=analysis) as analyze:
        assert process_one(settings) is True
    assert analyze.call_count == 1
    with connect(settings) as connection:
        job = connection.execute(
            "SELECT status, result_path, warnings_json FROM jobs WHERE id = ?",
            (job_id,),
        ).fetchone()
    assert job["status"] == "partial"
    output = Path(job["result_path"]).read_text(encoding="utf-8")
    assert "A process leads to a decision" in output
    assert "flowchart LR" in output
    assert "VISION_PAGE_LIMIT" in job["warnings_json"]


def test_worker_does_not_call_vision_provider_without_opt_in(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        min_free_disk_bytes=0,
        vision_api_base_url="http://vision.local/v1",
        vision_model="test-vision",
    )
    _enqueue_visual_job(settings, analyze_visuals=False)
    with patch("app.worker.analyze_visual_page") as analyze:
        assert process_one(settings) is True
    analyze.assert_not_called()


def test_worker_preserves_local_text_when_vision_provider_fails(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        min_free_disk_bytes=0,
        vision_api_base_url="http://vision.local/v1",
        vision_model="test-vision",
    )
    job_id = _enqueue_visual_job(settings)
    with patch("app.worker.analyze_visual_page", side_effect=VisionError("provider failed")):
        assert process_one(settings) is True
    with connect(settings) as connection:
        job = connection.execute(
            "SELECT status, result_path, warnings_json FROM jobs WHERE id = ?",
            (job_id,),
        ).fetchone()
    output = Path(job["result_path"]).read_text(encoding="utf-8")
    assert job["status"] == "partial"
    assert "Local labels and recovered text remain available for comparison." in output
    assert "VISION_FAILED" in job["warnings_json"]
