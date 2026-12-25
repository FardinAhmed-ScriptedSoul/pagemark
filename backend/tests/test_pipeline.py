import pymupdf

from app.config import Settings
from app.pipeline import _garbled_text, assemble_markdown, extract_page, validate_markdown


def test_native_text_is_preserved_with_page_markers(tmp_path):
    pdf_path = tmp_path / "simple.pdf"
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((72, 72), "Pagemark keeps source wording.")
        document.save(pdf_path)

    with pymupdf.open(pdf_path) as document:
        result = extract_page(document, 0, Settings(data_dir=tmp_path), {})

    markdown = assemble_markdown(
        "simple.pdf", [(1, result.markdown, result.method, list(result.warnings))]
    )
    validate_markdown(markdown, 1)
    assert "Pagemark keeps source wording." in markdown
    assert "<!-- page 1 -->" in markdown


def test_validation_rejects_missing_page_marker():
    try:
        validate_markdown("# output\n\n<!-- page 2 -->\n", 1)
    except ValueError as error:
        assert "one ordered marker" in str(error)
    else:
        raise AssertionError("missing page marker should fail validation")


def test_blank_page_is_explicit_in_assembled_output():
    markdown = assemble_markdown("blank.pdf", [(1, "", "native", [])])
    assert "[No extractable text on this page.]" in markdown


def test_garbled_native_text_is_routed_for_ocr():
    assert _garbled_text("symbol\ufffdtext\ufffd")
    assert not _garbled_text("Readable Bengali বাংলা text")
