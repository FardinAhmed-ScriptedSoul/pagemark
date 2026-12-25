import json
from unittest.mock import MagicMock, patch

import pymupdf
import pytest

from app.config import Settings
from app.vision import VisionError, analyze_visual_page


def _provider_response(analysis: dict[str, object]) -> MagicMock:
    response = MagicMock()
    response.read.return_value = json.dumps(
        {
            "choices": [
                {"message": {"content": json.dumps(analysis)}},
            ],
        }
    ).encode("utf-8")
    response.__enter__.return_value = response
    return response


def _page() -> pymupdf.Page:
    document = pymupdf.open()
    page = document.new_page()
    page.draw_rect(pymupdf.Rect(40, 40, 140, 100))
    return page


def _settings() -> Settings:
    return Settings(
        vision_api_base_url="https://vision.example/v1",
        vision_model="test-vision",
        vision_api_key="test-key",
    )


def test_vision_request_contains_bounded_image_and_untrusted_text_context():
    response = _provider_response(
        {
            "figure_type": "flowchart",
            "summary": "A process leads to a decision.",
            "labels": ["Process", "Decision"],
            "relationships": ["Process leads to Decision"],
            "mermaid": "flowchart LR\n  A[Process] --> B{Decision}",
        }
    )
    with patch("app.vision.build_opener") as build_opener:
        build_opener.return_value.open.return_value = response
        result = analyze_visual_page(_page(), "Recovered label", _settings())

    request = build_opener.return_value.open.call_args.args[0]
    body = json.loads(request.data)
    image_data = body["messages"][1]["content"][1]["image_url"]["url"]
    assert build_opener.return_value.open.call_args.kwargs["timeout"] == 120
    assert request.unredirected_hdrs["Authorization"] == "Bearer test-key"
    redirect_handler = build_opener.call_args.args[0]
    assert (
        redirect_handler.redirect_request(
            request,
            None,
            302,
            "Found",
            {},
            "https://untrusted.example/v1/chat/completions",
        )
        is None
    )
    assert body["model"] == "test-vision"
    assert "Recovered label" in body["messages"][1]["content"][0]["text"]
    assert image_data.startswith("data:image/jpeg;base64,")
    assert result.summary == "A process leads to a decision."
    assert result.mermaid.startswith("flowchart LR")


@pytest.mark.parametrize(
    "analysis",
    [
        {
            "figure_type": [],
            "summary": "A summary.",
            "labels": [],
            "relationships": [],
            "mermaid": None,
        },
        {
            "figure_type": "diagram",
            "summary": "A summary.",
            "labels": [],
            "relationships": [],
            "mermaid": "flowchartXYZ\n  A --> B",
        },
        {
            "figure_type": "diagram",
            "summary": "A summary.",
            "labels": [],
            "relationships": [],
            "mermaid": 'flowchart LR\n  click A "https://example.com"',
        },
        {
            "figure_type": "diagram",
            "summary": "A summary.",
            "labels": [],
            "relationships": [],
            "mermaid": 'flowchart LR\n  A["<img src=x onerror=alert(1)>"]',
        },
    ],
)
def test_vision_rejects_invalid_type_and_unsafe_mermaid(analysis):
    response = _provider_response(analysis)
    with patch("app.vision.build_opener") as build_opener:
        build_opener.return_value.open.return_value = response
        if isinstance(analysis["figure_type"], list):
            with pytest.raises(VisionError, match="unsupported figure type"):
                analyze_visual_page(_page(), "", _settings())
        else:
            result = analyze_visual_page(_page(), "", _settings())
            assert result.mermaid is None
            assert result.warnings == ("MERMAID_REJECTED",)
