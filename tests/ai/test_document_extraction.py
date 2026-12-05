"""Tests for multimodal document extraction and OCR (extractNoticeFromFile)."""

from __future__ import annotations

import asyncio
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from pypdf import PdfWriter

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.services.gemini import (
    ExtractedPage,
    extractNoticeFromFile,
)


def _mock_client(payload: dict) -> MagicMock:
    client = MagicMock()
    client.models.generate_content.return_value = SimpleNamespace(
        text=json.dumps(payload, ensure_ascii=False)
    )
    return client


def _make_blank_pdf_bytes(num_pages: int = 1) -> bytes:
    writer = PdfWriter()
    for _ in range(num_pages):
        writer.add_blank_page(width=612, height=792)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_digital_pdf_extraction_native() -> None:
    pages = [ExtractedPage(pageNumber=1, text="Kathmandu Metropolitan City Tender", warnings=[])]
    with patch(
        "backend.app.services.gemini.document_extraction._extract_native_pdf_pages",
        return_value=(pages, []),
    ):
        res = asyncio.run(extractNoticeFromFile(b"%PDF-1.4", "application/pdf"))
    assert res["extractionMethod"] == "native_pdf"
    assert res["detectedLanguages"] == ["en"]
    assert "[Page 1]" in res["extractedText"]


def test_scanned_pdf_ocr_fallback() -> None:
    pdf_bytes = _make_blank_pdf_bytes(2)
    payload = {
        "extractedText": "[Page 1]\nकाठमाडौं महानगरपालिका\n[Page 2]\n२०८२-११-१५",
        "pages": [
            {"pageNumber": 1, "text": "काठमाडौं महानगरपालिका", "warnings": []},
            {"pageNumber": 2, "text": "२०८२-११-१५", "warnings": []},
        ],
        "extractionMethod": "gemini_ocr",
        "detectedLanguages": ["ne"],
        "warnings": [],
    }
    res = asyncio.run(
        extractNoticeFromFile(pdf_bytes, "application/pdf", client=_mock_client(payload))
    )
    assert res["extractionMethod"] == "gemini_ocr"
    assert "२०८२-११-१५" in res["extractedText"]
    assert res["detectedLanguages"] == ["ne"]


def test_hybrid_pdf_extraction() -> None:
    native_pages = [ExtractedPage(pageNumber=1, text="Page 1 digital text", warnings=[])]
    payload = {
        "extractedText": "[Page 1]\nPage 1 digital text\n[Page 2]\nScanned table NPR 10,00,000",
        "pages": [
            {"pageNumber": 1, "text": "Page 1 digital text", "warnings": []},
            {"pageNumber": 2, "text": "Scanned table NPR 10,00,000", "warnings": []},
        ],
        "extractionMethod": "hybrid",
        "detectedLanguages": ["en"],
        "warnings": [],
    }
    with patch(
        "backend.app.services.gemini.document_extraction._extract_native_pdf_pages",
        return_value=(native_pages, [2]),
    ):
        res = asyncio.run(
            extractNoticeFromFile(b"%PDF-1.4", "application/pdf", client=_mock_client(payload))
        )
    assert res["extractionMethod"] == "hybrid"
    assert len(res["pages"]) == 2


@pytest.mark.parametrize("mime_type", ["image/jpeg", "image/jpg", "image/png", "image/webp"])
def test_image_ocr_formats(mime_type: str) -> None:
    payload = {
        "extractedText": "[Page 1]\nवडा नं. ५ सूचना | Ward 5 Notice",
        "pages": [{"pageNumber": 1, "text": "वडा नं. ५ सूचना | Ward 5 Notice", "warnings": []}],
        "extractionMethod": "gemini_ocr",
        "detectedLanguages": ["ne", "en"],
        "warnings": ["Bottom corner slightly blurry."],
    }
    res = asyncio.run(
        extractNoticeFromFile(b"fake-image-bytes", mime_type, client=_mock_client(payload))
    )
    assert res["extractionMethod"] == "gemini_ocr"
    assert set(res["detectedLanguages"]) == {"ne", "en"}
    assert len(res["warnings"]) == 1


def test_empty_or_unsupported_file_raises() -> None:
    with pytest.raises(ValueError):
        asyncio.run(extractNoticeFromFile(b"", "application/pdf"))

    with pytest.raises(ValueError):
        asyncio.run(extractNoticeFromFile(b"1234", "application/zip"))


def test_tables_monetary_amounts_and_multipage_refs() -> None:
    payload = {
        "extractedText": "[Page 1]\nItem | Amount\nRoad | NPR 25,00,000\n[Page 2]\nTotal: रु. २५,००,०००",
        "pages": [
            {"pageNumber": 1, "text": "Item | Amount\nRoad | NPR 25,00,000", "warnings": []},
            {"pageNumber": 2, "text": "Total: रु. २५,००,०००", "warnings": []},
        ],
        "extractionMethod": "gemini_ocr",
        "detectedLanguages": ["en", "ne"],
        "warnings": [],
    }
    res = asyncio.run(
        extractNoticeFromFile(_make_blank_pdf_bytes(2), "application/pdf", client=_mock_client(payload))
    )
    assert len(res["pages"]) == 2
    assert "NPR 25,00,000" in res["extractedText"]
    assert "रु. २५,००,०००" in res["extractedText"]


def test_blurry_and_rotated_image_produces_warnings() -> None:
    payload = {
        "extractedText": "[Page 1]\nवडा नं. ५",
        "pages": [
            {
                "pageNumber": 1,
                "text": "वडा नं. ५",
                "warnings": ["Image is rotated 90 degrees and bottom date is blurry."],
            }
        ],
        "extractionMethod": "gemini_ocr",
        "detectedLanguages": ["ne"],
        "warnings": ["Image is rotated 90 degrees and bottom date is blurry."],
    }
    res = asyncio.run(
        extractNoticeFromFile(b"blurry-img", "image/jpeg", client=_mock_client(payload))
    )
    assert len(res["warnings"]) == 1
    assert len(res["pages"][0]["warnings"]) == 1


def test_extraction_timeout_and_rate_limit() -> None:
    from google.genai import errors as genai_errors
    from backend.app.services.gemini import GeminiRateLimitError, GeminiServiceError

    rate_client = MagicMock()
    rate_client.models.generate_content.side_effect = genai_errors.APIError(
        code=429,
        response_json={"error": {"message": "Quota exceeded"}},
    )
    with pytest.raises(GeminiRateLimitError):
        asyncio.run(extractNoticeFromFile(b"img", "image/png", client=rate_client))

    timeout_client = MagicMock()
    timeout_client.models.generate_content.side_effect = TimeoutError("Request timed out")
    with pytest.raises(GeminiServiceError):
        asyncio.run(extractNoticeFromFile(b"img", "image/png", client=timeout_client))
