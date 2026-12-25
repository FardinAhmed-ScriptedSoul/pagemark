import json

from app.config import Settings
from app.db import connect, initialize
from app.pipeline import utc_now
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
