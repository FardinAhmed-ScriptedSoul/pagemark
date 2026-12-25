import tempfile
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import connect
from app.main import CHUNK_SIZE, create_app
from app.worker import process_one


def make_pdf() -> bytes:
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((72, 72), "A small, searchable document.")
        return document.tobytes()


def test_upload_requires_pdf_signature_and_owner_scoping(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        max_upload_bytes=10 * 1024 * 1024,
        min_free_disk_bytes=0,
        max_pdf_pages=10,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        payload = make_pdf()
        created = client.post(
            "/api/v1/uploads",
            json={"filename": "../../report.pdf", "size": len(payload)},
        )
        assert created.status_code == 201
        upload_id = created.json()["upload_id"]
        chunk = client.put(
            f"/api/v1/uploads/{upload_id}/chunks/0",
            content=payload,
            headers={"content-type": "application/octet-stream"},
        )
        assert chunk.status_code == 200
        assert (
            client.put(
                f"/api/v1/uploads/{upload_id}/chunks/0",
                content=payload,
                headers={"content-type": "application/octet-stream"},
            ).json()["duplicate"]
            is True
        )
        resumed = client.get(f"/api/v1/uploads/{upload_id}")
        assert resumed.json()["status"] == "receiving"
        assert resumed.json()["chunk_size"] == CHUNK_SIZE
        assert resumed.json()["received_chunks"] == [0]
        conflict = client.put(
            f"/api/v1/uploads/{upload_id}/chunks/0",
            content=payload[:-1] + bytes([payload[-1] ^ 1]),
            headers={"content-type": "application/octet-stream"},
        )
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "CONFLICT"
        queued = client.post("/api/v1/jobs", json={"upload_id": upload_id})
        assert queued.status_code == 202

        with TestClient(app) as other:
            assert other.get(f"/api/v1/jobs/{queued.json()['job_id']}").status_code == 401
        assert CHUNK_SIZE == 4 * 1024 * 1024


def test_vercel_deployment_origins_are_allowed_and_cookies_are_secure(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_URL", "pagemark-git-feature.vercel.app")
    monkeypatch.setenv("VERCEL_BRANCH_URL", "pagemark-git-dev.vercel.app")
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "pagemark.example")
    settings = Settings(data_dir=tmp_path)
    assert "https://pagemark-git-feature.vercel.app" in settings.allowed_origins
    assert "https://pagemark-git-dev.vercel.app" in settings.allowed_origins
    assert "https://pagemark.example" in settings.allowed_origins
    assert settings.cookie_is_secure
    with TestClient(create_app(settings)) as client:
        response = client.post(
            "/api/v1/uploads",
            json={"filename": "deployment.pdf", "size": 100},
            headers={"origin": "https://pagemark-git-feature.vercel.app"},
        )
    assert response.status_code == 201
    assert "; secure" in response.headers["set-cookie"].lower()


def test_vercel_uses_temporary_data_directory_without_explicit_override(
    monkeypatch,
):
    monkeypatch.delenv("DATA_DIR", raising=False)
    monkeypatch.setenv("VERCEL", "1")
    settings = Settings()
    assert settings.data_dir == Path(tempfile.gettempdir()) / "pagemark"


def test_invalid_pdf_content_is_rejected(tmp_path):
    settings = Settings(data_dir=tmp_path, min_free_disk_bytes=0)
    with TestClient(create_app(settings)) as client:
        data = b"%PDF-not a valid document"
        created = client.post(
            "/api/v1/uploads",
            json={"filename": "not-really.pdf", "size": len(data)},
        )
        upload_id = created.json()["upload_id"]
        uploaded = client.put(
            f"/api/v1/uploads/{upload_id}/chunks/0",
            content=data,
            headers={"content-type": "application/octet-stream"},
        )
        assert uploaded.status_code == 200
        response = client.post("/api/v1/jobs", json={"upload_id": upload_id})
        assert response.status_code == 422
        error = response.json()["error"]
        assert error["code"] == "VALIDATION_ERROR"
        assert error["request_id"] == response.headers["x-request-id"]
        missing_fields = client.post("/api/v1/uploads", json={})
        assert missing_fields.status_code == 422
        assert missing_fields.json()["error"]["code"] == "VALIDATION_ERROR"


def test_owner_upload_quota_rejects_unfinished_uploads(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        max_upload_bytes=10 * 1024 * 1024,
        min_free_disk_bytes=0,
        max_active_uploads_per_owner=1,
    )
    with TestClient(create_app(settings)) as client:
        first = client.post(
            "/api/v1/uploads",
            json={"filename": "first.pdf", "size": 100},
        )
        second = client.post(
            "/api/v1/uploads",
            json={"filename": "second.pdf", "size": 100},
        )
    assert first.status_code == 201
    assert second.status_code == 429
    assert second.json()["error"]["code"] == "RATE_LIMITED"


def test_visual_analysis_capability_is_opt_in_and_requires_configuration(tmp_path):
    settings = Settings(data_dir=tmp_path, min_free_disk_bytes=0)
    with TestClient(create_app(settings)) as client:
        capabilities = client.get("/api/v1/capabilities")
        assert capabilities.json() == {
            "visual_analysis_available": False,
            "max_visual_pages": settings.max_vision_pages,
        }
        payload = make_pdf()
        created = client.post(
            "/api/v1/uploads",
            json={"filename": "visual.pdf", "size": len(payload)},
        )
        assert created.status_code == 201
        upload_id = created.json()["upload_id"]
        uploaded = client.put(
            f"/api/v1/uploads/{upload_id}/chunks/0",
            content=payload,
            headers={"content-type": "application/octet-stream"},
        )
        assert uploaded.status_code == 200
        response = client.post(
            "/api/v1/jobs",
            json={"upload_id": upload_id, "analyze_visuals": True},
        )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"


def test_visual_analysis_capability_accepts_valid_configured_endpoint(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        vision_api_base_url="http://vision.local/v1",
        vision_model="test-vision",
    )
    with TestClient(create_app(settings)) as client:
        capabilities = client.get("/api/v1/capabilities").json()
    assert capabilities == {
        "visual_analysis_available": True,
        "max_visual_pages": settings.max_vision_pages,
    }


def test_conversion_and_selected_page_rescan(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        max_upload_bytes=10 * 1024 * 1024,
        min_free_disk_bytes=0,
        max_pdf_pages=10,
    )
    with pymupdf.open() as document:
        first = document.new_page()
        first.insert_text((72, 72), "The first source page is stable.")
        second = document.new_page()
        second.insert_text((72, 72), "The second source page can be rescanned.")
        payload = document.tobytes()

    with TestClient(create_app(settings)) as client:
        created = client.post(
            "/api/v1/uploads",
            json={"filename": "pages.pdf", "size": len(payload)},
        )
        upload_id = created.json()["upload_id"]
        assert (
            client.put(
                f"/api/v1/uploads/{upload_id}/chunks/0",
                content=payload,
                headers={"content-type": "application/octet-stream"},
            ).status_code
            == 200
        )
        original = client.post("/api/v1/jobs", json={"upload_id": upload_id}).json()

        assert process_one(settings) is True
        assert client.get(f"/api/v1/jobs/{original['job_id']}").json()["status"] == "completed"
        rescan = client.post(
            f"/api/v1/jobs/{original['job_id']}/rescan",
            json={"pages": [1]},
        )
        assert rescan.status_code == 202
        new_job = rescan.json()["job_id"]
        with connect(settings) as connection:
            copied = connection.execute(
                "SELECT page_number FROM pages WHERE job_id = ?", (new_job,)
            ).fetchall()
        assert [row["page_number"] for row in copied] == [2]

        assert process_one(settings) is True
        result = client.get(f"/api/v1/jobs/{new_job}/preview")
        assert result.status_code == 200
        assert "<!-- page 1 -->" in result.text
        assert "<!-- page 2 -->" in result.text
        download = client.get(f"/api/v1/jobs/{new_job}/result")
        assert download.status_code == 200
        assert download.headers["content-type"].startswith("text/markdown")
        events = client.get(f"/api/v1/jobs/{new_job}/events")
        assert "event: completed" in events.text

        invalid_page = client.post(
            f"/api/v1/jobs/{original['job_id']}/rescan",
            json={"pages": [3]},
        )
        assert invalid_page.status_code == 422
