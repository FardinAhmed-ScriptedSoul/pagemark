from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import os
import shutil
import sqlite3
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pymupdf
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import Settings, get_settings
from app.db import connect, initialize
from app.pipeline import utc_now
from app.security import OWNER_COOKIE, new_id, new_owner_token, owner_hash, safe_display_filename

logger = logging.getLogger("pagemark.api")
CHUNK_SIZE = 4 * 1024 * 1024
OWNER_COOKIE_MAX_AGE = 60 * 60 * 24 * 30
TERMINAL_STATES = {"completed", "partial", "failed", "cancelled", "expired"}


class CreateUpload(BaseModel):
    filename: str = Field(min_length=1, max_length=512)
    size: int = Field(gt=0)


class CreateJob(BaseModel):
    upload_id: str
    force_ocr: bool = False
    analyze_visuals: bool = False


class RescanRequest(BaseModel):
    force_ocr: bool = False
    analyze_visuals: bool = False
    pages: list[int] | None = Field(default=None, min_length=1)

    model_config = ConfigDict(extra="forbid")


def _now_plus(hours: int) -> str:
    return (datetime.now(UTC) + timedelta(hours=hours)).isoformat()


def _set_owner_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        OWNER_COOKIE,
        token,
        max_age=OWNER_COOKIE_MAX_AGE,
        httponly=True,
        secure=settings.cookie_is_secure,
        samesite="strict",
        path="/",
    )


def _owner_for_request(request: Request) -> str:
    token = request.cookies.get(OWNER_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Owner cookie is required")
    return owner_hash(token)


def _verify_origin(request: Request, settings: Settings) -> None:
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") not in {item.rstrip("/") for item in settings.allowed_origins}:
        raise HTTPException(status_code=403, detail="Request origin is not allowed")


def _upload_dir(settings: Settings, upload_id: str) -> Path:
    return settings.data_dir / "uploads" / upload_id


def _job_dir(settings: Settings, job_id: str) -> Path:
    return settings.data_dir / "jobs" / job_id


def _job_for_owner(settings: Settings, job_id: str, owner: str):
    with connect(settings) as connection:
        row = connection.execute(
            "SELECT * FROM jobs WHERE id = ? AND owner_hash = ?", (job_id, owner)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return dict(row)


def _job_status(job: dict[str, object]) -> dict[str, object]:
    warnings = json.loads(str(job["warnings_json"]))
    return {
        "job_id": job["id"],
        "status": job["status"],
        "stage": job["stage"],
        "pages_total": job["page_count"],
        "pages_completed": job["pages_completed"],
        "warnings": warnings,
        "result_available": job["status"] in {"completed", "partial"}
        and bool(job.get("result_path"))
        and Path(str(job["result_path"])).is_file(),
    }


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        initialize(app_settings)
        (app_settings.data_dir / "uploads").mkdir(parents=True, exist_ok=True)
        (app_settings.data_dir / "jobs").mkdir(parents=True, exist_ok=True)
        yield

    app = FastAPI(title="Pagemark API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(app_settings.allowed_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", "Last-Event-ID"],
    )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        request_id = os.urandom(16).hex()
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        if app_settings.cookie_is_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, error: StarletteHTTPException) -> JSONResponse:
        codes = {
            400: "INVALID_REQUEST",
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            409: "CONFLICT",
            413: "LIMIT_EXCEEDED",
            415: "INVALID_PDF",
            422: "VALIDATION_ERROR",
            429: "RATE_LIMITED",
            503: "SERVICE_UNAVAILABLE",
            507: "STORAGE_FULL",
        }
        request_id = getattr(request.state, "request_id", "unknown")
        message = (
            error.detail if isinstance(error.detail, str) else "The request could not be completed."
        )
        return JSONResponse(
            status_code=error.status_code,
            content={
                "error": {
                    "code": codes.get(error.status_code, "REQUEST_FAILED"),
                    "message": message,
                    "request_id": request_id,
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, _: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Request validation failed.",
                    "request_id": getattr(request.state, "request_id", "unknown"),
                }
            },
        )

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, error: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "unknown")
        logger.exception(
            "request_failed",
            extra={"request_id": request_id, "error_type": type(error).__name__},
        )
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "The request could not be completed.",
                    "request_id": request_id,
                }
            },
        )

    @app.get("/api/v1/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/v1/ready")
    def ready() -> dict[str, str]:
        try:
            with connect(app_settings) as connection:
                connection.execute("SELECT 1").fetchone()
            if not app_settings.data_dir.is_dir():
                raise OSError("data directory is missing")
        except (OSError, sqlite3.Error) as error:
            logger.error("readiness_failed", extra={"error_type": type(error).__name__})
            raise HTTPException(status_code=503, detail="Service is not ready") from error
        return {"status": "ready"}

    @app.get("/api/v1/capabilities")
    def capabilities() -> dict[str, object]:
        return {
            "visual_analysis_available": app_settings.vision_configured,
            "max_visual_pages": app_settings.max_vision_pages,
        }

    @app.post("/api/v1/uploads", status_code=201)
    def create_upload(
        body: CreateUpload, request: Request, response: Response
    ) -> dict[str, object]:
        _verify_origin(request, app_settings)
        if app_settings.max_upload_bytes and body.size > app_settings.max_upload_bytes:
            raise HTTPException(status_code=413, detail="Upload exceeds the configured size limit")

        token = request.cookies.get(OWNER_COOKIE) or new_owner_token()
        owner = owner_hash(token)
        upload_id = new_id()
        chunks = math.ceil(body.size / CHUNK_SIZE)
        now = utc_now()
        one_hour_ago = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
        free_bytes = shutil.disk_usage(app_settings.data_dir).free
        with connect(app_settings) as connection:
            connection.execute("BEGIN IMMEDIATE")
            active = connection.execute(
                """
                SELECT COUNT(*) AS count FROM uploads
                 WHERE owner_hash = ? AND status = 'receiving' AND expires_at > ?
                """,
                (owner, now),
            ).fetchone()["count"]
            if active >= app_settings.max_active_uploads_per_owner:
                raise HTTPException(status_code=429, detail="Too many unfinished uploads")
            recent = connection.execute(
                "SELECT COUNT(*) AS count FROM uploads WHERE owner_hash = ? AND created_at > ?",
                (owner, one_hour_ago),
            ).fetchone()["count"]
            if recent >= app_settings.max_uploads_per_hour_per_owner:
                raise HTTPException(status_code=429, detail="Upload rate limit reached")
            reserved = connection.execute(
                """
                SELECT COALESCE(
                    SUM(u.expected_size - COALESCE(c.received_bytes, 0)), 0
                ) AS bytes
                  FROM uploads u
                  LEFT JOIN (
                      SELECT upload_id, SUM(size) AS received_bytes
                        FROM upload_chunks GROUP BY upload_id
                  ) c ON c.upload_id = u.id
                 WHERE u.status = 'receiving' AND u.expires_at > ?
                """,
                (now,),
            ).fetchone()["bytes"]
            if body.size + int(reserved) > free_bytes - app_settings.min_free_disk_bytes:
                raise HTTPException(
                    status_code=507, detail="Not enough free storage for this upload"
                )
            connection.execute(
                """
                INSERT INTO uploads
                    (id, owner_hash, filename, expected_size, chunk_count, status,
                     created_at, expires_at)
                VALUES (?, ?, ?, ?, ?, 'receiving', ?, ?)
                """,
                (
                    upload_id,
                    owner,
                    safe_display_filename(body.filename),
                    body.size,
                    chunks,
                    now,
                    _now_plus(app_settings.upload_retention_hours),
                ),
            )
        _upload_dir(app_settings, upload_id).mkdir(parents=True, exist_ok=True)
        _set_owner_cookie(response, token, app_settings)
        return {
            "upload_id": upload_id,
            "chunk_size": CHUNK_SIZE,
            "chunk_count": chunks,
            "expires_at": _now_plus(app_settings.upload_retention_hours),
        }

    @app.put("/api/v1/uploads/{upload_id}/chunks/{number}")
    async def put_chunk(
        upload_id: str,
        number: int,
        request: Request,
    ) -> dict[str, object]:
        _verify_origin(request, app_settings)
        owner = _owner_for_request(request)
        with connect(app_settings) as connection:
            upload = connection.execute(
                "SELECT * FROM uploads WHERE id = ? AND owner_hash = ?",
                (upload_id, owner),
            ).fetchone()
            existing = connection.execute(
                "SELECT size, sha256 FROM upload_chunks WHERE upload_id = ? AND number = ?",
                (upload_id, number),
            ).fetchone()
        if upload is None or upload["status"] != "receiving":
            raise HTTPException(status_code=404, detail="Upload not found")
        if number < 0 or number >= int(upload["chunk_count"]):
            raise HTTPException(status_code=404, detail="Chunk number is outside this upload")

        expected_size = min(
            CHUNK_SIZE,
            int(upload["expected_size"]) - number * CHUNK_SIZE,
        )
        payload = bytearray()
        async for block in request.stream():
            payload.extend(block)
            if len(payload) > CHUNK_SIZE:
                raise HTTPException(status_code=413, detail="Chunk exceeds the 4 MiB limit")
        if len(payload) != expected_size:
            raise HTTPException(status_code=400, detail="Chunk size does not match upload manifest")
        digest = hashlib.sha256(payload).hexdigest()
        if existing:
            if int(existing["size"]) == len(payload) and existing["sha256"] == digest:
                return {"received": number, "duplicate": True}
            raise HTTPException(status_code=409, detail="Chunk retry conflicts with stored data")

        target = _upload_dir(app_settings, upload_id) / f"{number:08d}.part"
        try:
            with target.open("xb") as chunk_file:
                chunk_file.write(payload)
        except FileExistsError:
            saved_digest = hashlib.sha256(target.read_bytes()).hexdigest()
            if saved_digest != digest:
                raise HTTPException(
                    status_code=409, detail="Chunk file conflicts with stored data"
                ) from None
        with connect(app_settings) as connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO upload_chunks(upload_id, number, size, sha256)
                VALUES (?, ?, ?, ?)
                """,
                (upload_id, number, len(payload), digest),
            )
            stored = connection.execute(
                "SELECT sha256 FROM upload_chunks WHERE upload_id = ? AND number = ?",
                (upload_id, number),
            ).fetchone()
        if stored is None or stored["sha256"] != digest:
            raise HTTPException(status_code=409, detail="Chunk was concurrently replaced")
        return {"received": number, "duplicate": False}

    @app.get("/api/v1/uploads/{upload_id}")
    def get_upload(upload_id: str, request: Request) -> dict[str, object]:
        owner = _owner_for_request(request)
        with connect(app_settings) as connection:
            upload = connection.execute(
                "SELECT * FROM uploads WHERE id = ? AND owner_hash = ?",
                (upload_id, owner),
            ).fetchone()
            chunks = connection.execute(
                "SELECT number FROM upload_chunks WHERE upload_id = ? ORDER BY number",
                (upload_id,),
            ).fetchall()
        if upload is None:
            raise HTTPException(status_code=404, detail="Upload not found")
        return {
            "upload_id": upload_id,
            "status": upload["status"],
            "received_chunks": [int(row["number"]) for row in chunks],
            "chunk_count": upload["chunk_count"],
            "chunk_size": CHUNK_SIZE,
        }

    @app.post("/api/v1/jobs", status_code=202)
    def create_job(body: CreateJob, request: Request) -> dict[str, object]:
        _verify_origin(request, app_settings)
        if body.analyze_visuals and not app_settings.vision_configured:
            raise HTTPException(
                status_code=503,
                detail="Visual analysis requires a configured vision-compatible endpoint.",
            )
        owner = _owner_for_request(request)
        with connect(app_settings) as connection:
            upload = connection.execute(
                "SELECT * FROM uploads WHERE id = ? AND owner_hash = ?",
                (body.upload_id, owner),
            ).fetchone()
            chunks = connection.execute(
                "SELECT number, size FROM upload_chunks WHERE upload_id = ? ORDER BY number",
                (body.upload_id,),
            ).fetchall()
        if upload is None or upload["status"] != "receiving":
            raise HTTPException(status_code=404, detail="Upload not found")
        if len(chunks) != int(upload["chunk_count"]):
            raise HTTPException(status_code=409, detail="Upload is incomplete")

        upload_dir = _upload_dir(app_settings, body.upload_id)
        job_id = new_id()
        job_dir = _job_dir(app_settings, job_id)
        job_dir.mkdir(parents=True, exist_ok=False)
        source_path = job_dir / "source.pdf"
        actual_size = 0
        try:
            with source_path.open("wb") as output:
                for expected_number, chunk in enumerate(chunks):
                    if int(chunk["number"]) != expected_number:
                        raise HTTPException(status_code=409, detail="Upload has a missing chunk")
                    chunk_path = upload_dir / f"{expected_number:08d}.part"
                    with chunk_path.open("rb") as source:
                        shutil.copyfileobj(source, output, length=1024 * 1024)
                    actual_size += int(chunk["size"])
            if actual_size != int(upload["expected_size"]):
                raise HTTPException(status_code=400, detail="Assembled upload size is invalid")
            with source_path.open("rb") as source:
                if source.read(5) != b"%PDF-":
                    raise HTTPException(status_code=415, detail="Uploaded content is not a PDF")
            with pymupdf.open(source_path) as document:
                if document.needs_pass:
                    raise HTTPException(
                        status_code=422, detail="Password-protected PDFs are not supported"
                    )
                if document.page_count < 1 or document.page_count > app_settings.max_pdf_pages:
                    raise HTTPException(
                        status_code=413, detail="PDF page count is outside configured limits"
                    )
                page_count = document.page_count
        except HTTPException:
            shutil.rmtree(job_dir, ignore_errors=True)
            raise
        except (pymupdf.FileDataError, OSError, ValueError) as error:
            shutil.rmtree(job_dir, ignore_errors=True)
            logger.info(
                "pdf_validation_failed",
                extra={
                    "error_type": type(error).__name__,
                    "request_id": getattr(request.state, "request_id", "unknown"),
                },
            )
            raise HTTPException(
                status_code=422, detail="The uploaded file is not a readable PDF"
            ) from error

        now = utc_now()
        with connect(app_settings) as connection:
            connection.execute(
                """
                INSERT INTO jobs
                    (id, owner_hash, original_filename, status, stage, page_count,
                     options_json, created_at, updated_at, expires_at)
                VALUES (?, ?, ?, 'queued', 'queued', ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    owner,
                    upload["filename"],
                    page_count,
                    json.dumps(
                        {
                            "force_ocr": body.force_ocr,
                            "analyze_visuals": body.analyze_visuals,
                        }
                    ),
                    now,
                    now,
                    _now_plus(app_settings.retention_hours),
                ),
            )
            connection.execute(
                "UPDATE uploads SET status = 'consumed' WHERE id = ?", (body.upload_id,)
            )
        shutil.rmtree(upload_dir, ignore_errors=True)
        return {
            "job_id": job_id,
            "status": "queued",
            "page_count": page_count,
            "status_url": f"/api/v1/jobs/{job_id}",
            "events_url": f"/api/v1/jobs/{job_id}/events",
        }

    @app.get("/api/v1/jobs/{job_id}")
    def get_job(job_id: str, request: Request) -> dict[str, object]:
        job = _job_for_owner(app_settings, job_id, _owner_for_request(request))
        return _job_status(job)

    @app.get("/api/v1/jobs/{job_id}/events")
    async def job_events(job_id: str, request: Request) -> StreamingResponse:
        owner = _owner_for_request(request)
        _job_for_owner(app_settings, job_id, owner)

        async def events() -> AsyncIterator[str]:
            last_payload = ""
            last_heartbeat = time.monotonic()
            while True:
                if await request.is_disconnected():
                    break
                job = _job_for_owner(app_settings, job_id, owner)
                payload = json.dumps(_job_status(job), separators=(",", ":"))
                if payload != last_payload:
                    event = "completed" if job["status"] in TERMINAL_STATES else "progress"
                    yield f"event: {event}\ndata: {payload}\n\n"
                    last_payload = payload
                    last_heartbeat = time.monotonic()
                    if job["status"] in TERMINAL_STATES:
                        break
                elif time.monotonic() - last_heartbeat >= 15:
                    yield ": heartbeat\n\n"
                    last_heartbeat = time.monotonic()
                await asyncio.sleep(1)

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/api/v1/jobs/{job_id}/preview")
    def preview(job_id: str, request: Request) -> PlainTextResponse:
        job = _job_for_owner(app_settings, job_id, _owner_for_request(request))
        if job["status"] not in {"completed", "partial"} or not job["result_path"]:
            raise HTTPException(status_code=409, detail="Markdown result is not ready")
        path = Path(str(job["result_path"]))
        if not path.is_file():
            raise HTTPException(status_code=410, detail="Markdown result has expired")
        return PlainTextResponse(path.read_text(encoding="utf-8"), media_type="text/markdown")

    @app.get("/api/v1/jobs/{job_id}/result")
    def download(job_id: str, request: Request) -> FileResponse:
        job = _job_for_owner(app_settings, job_id, _owner_for_request(request))
        if job["status"] not in {"completed", "partial"} or not job["result_path"]:
            raise HTTPException(status_code=409, detail="Markdown result is not ready")
        path = Path(str(job["result_path"]))
        if not path.is_file():
            raise HTTPException(status_code=410, detail="Markdown result has expired")
        filename = Path(str(job["original_filename"])).stem[:100] + ".md"
        return FileResponse(path, media_type="text/markdown; charset=utf-8", filename=filename)

    @app.post("/api/v1/jobs/{job_id}/rescan", status_code=202)
    def rescan(job_id: str, body: RescanRequest, request: Request) -> dict[str, object]:
        _verify_origin(request, app_settings)
        if body.analyze_visuals and not app_settings.vision_configured:
            raise HTTPException(
                status_code=503,
                detail="Visual analysis requires a configured vision-compatible endpoint.",
            )
        owner = _owner_for_request(request)
        original = _job_for_owner(app_settings, job_id, owner)
        if original["status"] not in {"completed", "partial", "failed"}:
            raise HTTPException(
                status_code=409, detail="Job cannot be rescanned in its current state"
            )
        source = _job_dir(app_settings, job_id) / "source.pdf"
        if not source.is_file():
            raise HTTPException(status_code=410, detail="Source PDF has expired; upload it again")
        page_count = original["page_count"]
        requested_pages = set(body.pages or [])
        if requested_pages and (
            page_count is None or min(requested_pages) < 1 or max(requested_pages) > int(page_count)
        ):
            raise HTTPException(
                status_code=422, detail="Rescan page number is outside the document"
            )
        new_job_id = new_id()
        new_dir = _job_dir(app_settings, new_job_id)
        new_dir.mkdir(parents=True, exist_ok=False)
        shutil.copyfile(source, new_dir / "source.pdf")
        now = utc_now()
        with connect(app_settings) as connection:
            connection.execute(
                """
                INSERT INTO jobs
                    (id, owner_hash, original_filename, status, stage, page_count, options_json,
                     parent_job_id, created_at, updated_at, expires_at)
                VALUES (?, ?, ?, 'queued', 'queued', ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_job_id,
                    owner,
                    original["original_filename"],
                    page_count,
                    json.dumps(
                        {
                            "force_ocr": body.force_ocr,
                            "analyze_visuals": body.analyze_visuals,
                            "pages": body.pages,
                        }
                    ),
                    job_id,
                    now,
                    now,
                    _now_plus(app_settings.retention_hours),
                ),
            )
            if requested_pages:
                old_pages = connection.execute(
                    """
                    SELECT page_number, status, method, markdown, warnings_json
                      FROM pages WHERE job_id = ? AND status = 'completed'
                    """,
                    (job_id,),
                ).fetchall()
                copied = 0
                for row in old_pages:
                    if int(row["page_number"]) in requested_pages:
                        continue
                    connection.execute(
                        """
                        INSERT INTO pages
                            (job_id, page_number, status, method, markdown,
                             warnings_json, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            new_job_id,
                            row["page_number"],
                            row["status"],
                            row["method"],
                            row["markdown"],
                            row["warnings_json"],
                            now,
                        ),
                    )
                    copied += 1
                connection.execute(
                    "UPDATE jobs SET pages_completed = ? WHERE id = ?",
                    (copied, new_job_id),
                )
        return {
            "job_id": new_job_id,
            "status": "queued",
            "status_url": f"/api/v1/jobs/{new_job_id}",
        }

    @app.post("/api/v1/jobs/{job_id}/cancel")
    def cancel(job_id: str, request: Request) -> dict[str, str]:
        _verify_origin(request, app_settings)
        owner = _owner_for_request(request)
        job = _job_for_owner(app_settings, job_id, owner)
        if job["status"] == "queued":
            status, stage = "cancelled", "cancelled"
        elif job["status"] == "processing":
            status, stage = "processing", str(job["stage"])
        else:
            raise HTTPException(status_code=409, detail="Job is not cancellable")
        with connect(app_settings) as connection:
            connection.execute(
                """
                UPDATE jobs SET status = ?, stage = ?, cancel_requested = 1, updated_at = ?
                 WHERE id = ?
                """,
                (status, stage, utc_now(), job_id),
            )
        return {
            "job_id": job_id,
            "status": "cancelled" if status == "cancelled" else "cancellation_requested",
        }

    @app.delete("/api/v1/jobs/{job_id}", status_code=204)
    def delete_job(job_id: str, request: Request) -> Response:
        _verify_origin(request, app_settings)
        owner = _owner_for_request(request)
        _job_for_owner(app_settings, job_id, owner)
        with connect(app_settings) as connection:
            connection.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
        shutil.rmtree(_job_dir(app_settings, job_id), ignore_errors=True)
        return Response(status_code=204)

    static_dir = Path(
        os.getenv("STATIC_DIR", Path(__file__).resolve().parents[2] / "frontend" / "dist")
    )
    if static_dir.is_dir():
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")

    return app


app = create_app()
