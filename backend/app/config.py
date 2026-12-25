from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


def _int_env(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        parsed = int(value)
    except ValueError as error:
        raise ValueError(f"{name} must be an integer") from error
    if parsed < 0:
        raise ValueError(f"{name} cannot be negative")
    return parsed


@dataclass(frozen=True)
class Settings:
    data_dir: Path = Path(os.getenv("DATA_DIR", "./data"))
    public_origin: str = os.getenv("PUBLIC_ORIGIN", "http://localhost:5173")
    allowed_origins: tuple[str, ...] = tuple(
        item.strip()
        for item in os.getenv(
            "ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:8000"
        ).split(",")
        if item.strip()
    )
    max_upload_bytes: int = _int_env("MAX_UPLOAD_MB", 250) * 1024 * 1024
    min_free_disk_bytes: int = _int_env("MIN_FREE_DISK_MB", 256) * 1024 * 1024
    max_pdf_pages: int = _int_env("MAX_PDF_PAGES", 1000)
    max_active_uploads_per_owner: int = _int_env("MAX_ACTIVE_UPLOADS_PER_OWNER", 3)
    max_uploads_per_hour_per_owner: int = _int_env("MAX_UPLOADS_PER_HOUR_PER_OWNER", 10)
    retention_hours: int = _int_env("RETENTION_HOURS", 24)
    upload_retention_hours: int = _int_env("UPLOAD_RETENTION_HOURS", 2)
    job_timeout_seconds: int = _int_env("JOB_TIMEOUT_SECONDS", 1800)
    max_job_attempts: int = _int_env("MAX_JOB_ATTEMPTS", 3)
    ocr_languages: str = os.getenv("OCR_LANGUAGES", "eng+ben")
    ocr_dpi: int = _int_env("OCR_DPI", 300)
    vision_api_base_url: str = os.getenv("VISION_API_BASE_URL", "").strip().rstrip("/")
    vision_model: str = os.getenv("VISION_MODEL", "").strip()
    vision_api_key: str = os.getenv("VISION_API_KEY", "")
    vision_timeout_seconds: int = _int_env("VISION_TIMEOUT_SECONDS", 120)
    max_vision_pages: int = _int_env("MAX_VISION_PAGES", 20)
    vision_dpi: int = _int_env("VISION_DPI", 120)
    max_vision_image_bytes: int = _int_env("MAX_VISION_IMAGE_MB", 5) * 1024 * 1024
    cookie_secure: bool = os.getenv("COOKIE_SECURE", "false").lower() == "true"

    @property
    def vision_configured(self) -> bool:
        if (
            not self.vision_model
            or self.vision_timeout_seconds < 1
            or self.max_vision_pages < 1
            or self.vision_dpi < 1
            or self.max_vision_image_bytes < 1
        ):
            return False
        try:
            endpoint = urlsplit(self.vision_api_base_url)
            _ = endpoint.port
        except ValueError:
            return False
        return (
            endpoint.scheme in {"http", "https"}
            and bool(endpoint.hostname)
            and not endpoint.query
            and not endpoint.fragment
            and endpoint.username is None
            and endpoint.password is None
        )

    @property
    def cookie_is_secure(self) -> bool:
        return self.cookie_secure or self.public_origin.lower().startswith("https://")

    @property
    def database_path(self) -> Path:
        return self.data_dir / "pagemark.sqlite3"


def get_settings() -> Settings:
    return Settings()
