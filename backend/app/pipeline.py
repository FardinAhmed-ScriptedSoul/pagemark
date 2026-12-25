from __future__ import annotations

import json
import logging
import shutil
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import pymupdf

from app.config import Settings

logger = logging.getLogger(__name__)

StageCallback = Callable[[str], None]


@dataclass(frozen=True)
class PageResult:
    markdown: str
    method: str
    warnings: tuple[str, ...] = ()


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _page_has_visual_content(page: pymupdf.Page) -> bool:
    return bool(page.get_images(full=True) or page.get_drawings())


def _garbled_text(text: str) -> bool:
    if len(text) < 3:
        return False
    suspicious = sum(
        1
        for character in text
        if character == "\ufffd"
        or (unicodedata.category(character).startswith("C") and not character.isspace())
    )
    return suspicious / len(text) > 0.05


def _layout_markdown(document: pymupdf.Document, page_number: int) -> str:
    import pymupdf4llm

    extracted = pymupdf4llm.to_markdown(
        document,
        pages=[page_number],
        show_progress=False,
    )
    return extracted.strip()


def extract_page(
    document: pymupdf.Document,
    page_number: int,
    settings: Settings,
    options: dict[str, object],
    stage_callback: StageCallback | None = None,
) -> PageResult:
    page = document.load_page(page_number)
    native_text = page.get_text("text", sort=True).strip()
    has_visuals = _page_has_visual_content(page)
    likely_scanned = len(native_text) < 50 and has_visuals
    garbled = _garbled_text(native_text)
    force_ocr = bool(options.get("force_ocr", False))
    warnings: list[str] = []
    if garbled:
        warnings.append("GARBLED_TEXT_LAYER")

    if force_ocr or likely_scanned or garbled:
        if stage_callback:
            stage_callback("ocr")
        if shutil.which("tesseract"):
            try:
                text_page = page.get_textpage_ocr(
                    language=settings.ocr_languages,
                    dpi=settings.ocr_dpi,
                    full=True,
                )
                ocr_text = page.get_text("text", textpage=text_page, sort=True).strip()
                if ocr_text:
                    native_text = ocr_text
                    method = "tesseract"
                else:
                    method = "native"
                    warnings.append("OCR_EMPTY")
            except (RuntimeError, ValueError) as error:
                logger.warning(
                    "page_ocr_failed",
                    extra={"page_number": page_number + 1, "error_type": type(error).__name__},
                )
                method = "native"
                warnings.append("OCR_FAILED")
        else:
            method = "native"
            warnings.append("OCR_UNAVAILABLE")
    else:
        method = "native"

    if stage_callback:
        stage_callback("extracting_text")

    if not native_text:
        if has_visuals and not any(item.startswith("OCR_") for item in warnings):
            warnings.append("VISUAL_NOT_INTERPRETED")
        return PageResult("", method, tuple(warnings))

    if method == "native" and not force_ocr:
        layout_text = _layout_markdown(document, page_number)
        if layout_text:
            return PageResult(layout_text, method, tuple(warnings))

    return PageResult(native_text, method, tuple(warnings))


def assemble_markdown(
    filename: str,
    pages: list[tuple[int, str, str, list[str]]],
) -> str:
    output = [f"# {filename}", ""]
    for number, markdown, method, warnings in pages:
        output.extend([f"<!-- page {number} -->", ""])
        if markdown:
            output.extend([markdown.strip(), ""])
        elif "VISUAL_NOT_INTERPRETED" in warnings:
            output.extend(["[Visual content could not be interpreted automatically.]", ""])
        else:
            output.extend(["[No extractable text on this page.]", ""])
        for warning in warnings:
            output.append(f"> Extraction note: `{warning}` (method: {method}).")
        if warnings:
            output.append("")
    return "\n".join(output).rstrip() + "\n"


def validate_markdown(markdown: str, page_count: int) -> None:
    encoded = markdown.encode("utf-8")
    if not encoded.strip():
        raise ValueError("Generated Markdown is empty")
    markers = [
        line
        for line in markdown.splitlines()
        if line.startswith("<!-- page ") and line.endswith(" -->")
    ]
    expected = [f"<!-- page {number} -->" for number in range(1, page_count + 1)]
    if markers != expected:
        raise ValueError("Generated Markdown does not contain one ordered marker per source page")


def options_from_json(raw: str) -> dict[str, object]:
    decoded = json.loads(raw)
    return decoded if isinstance(decoded, dict) else {}
