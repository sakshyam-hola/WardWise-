"""Regression tests added during the WardWise full-stack audit."""

import asyncio
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.repositories.database import WardWiseRepository  # noqa: E402
from app.services.ai_client import GeminiServiceBridge, get_ai_bridge  # noqa: E402


def _build_pdf_bytes(pages: list[str]) -> bytes:
    """Create a minimal valid multi-page PDF using pypdf."""
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    for text in pages:
        page = writer.add_blank_page(width=612, height=792)
        if text:
            font = DictionaryObject(
                {
                    NameObject("/Type"): NameObject("/Font"),
                    NameObject("/Subtype"): NameObject("/Type1"),
                    NameObject("/BaseFont"): NameObject("/Helvetica"),
                }
            )
            font_ref = writer._add_object(font)
            page[NameObject("/Resources")] = DictionaryObject(
                {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
            )
            escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1"))
            page[NameObject("/Contents")] = writer._add_object(stream)

    import io

    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_ai_bridge_awaits_async_qa_and_maps_detailed_evidence(monkeypatch):
    """Regression: answer_notice_question must await async Member 2 functions and map evidence."""
    import app.services.ai_client as ai_client_mod

    async def fake_async_qa(document_text: str, question: str) -> dict:
        await asyncio.sleep(0)
        return {
            "answer": "Bids must be submitted by 2083-09-05.",
            "language": "en",
            "cannot_answer": False,
            "source_pages": [2],
            "source_sections": ["Section 4: Submission"],
            "supporting_excerpt": "Bids must be submitted before 2083-09-05 17:00.",
            "confidence": "high",
            "caveats": [],
        }

    monkeypatch.setattr(ai_client_mod, "_resolve_callable", lambda *args, **kwargs: fake_async_qa)

    bridge = GeminiServiceBridge()
    answer, cannot_answer, evidence = asyncio.run(
        bridge.answer_notice_question("[Page 2]\nBids must be submitted before 2083-09-05.", "Deadline?")
    )

    assert "2083-09-05" in answer
    assert cannot_answer is False
    assert len(evidence) == 1
    assert evidence[0].page == 2
    assert evidence[0].section == "Section 4: Submission"
    assert "2083-09-05" in evidence[0].quote


def test_feed_metadata_preserves_missing_fields_and_uncertainties_and_scanned_pdf_ocr(
    tmp_path: Path, monkeypatch
):
    """Regression: feed metadata preserves missingFields/uncertainties and scanned PDFs use OCR."""
    db_path = tmp_path / "audit_reg.db"
    upload_dir = tmp_path / "uploads"

    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("DEMO_ADMIN_TOKEN", "audit-token")
    get_settings.cache_clear()

    class MockOcrBridge(GeminiServiceBridge):
        async def extract_notice_from_file(self, file_bytes: bytes, mime_type: str, filename=None):
            from app.schemas.notice import NoticeFileExtraction, SourcePage

            return NoticeFileExtraction(
                extractedText="[Page 1]\nWard 7 Scanned Notice",
                pageCount=1,
                pages=[SourcePage(page=1, text="Ward 7 Scanned Notice")],
                extractionMethod="gemini_multimodal",
                detectedLanguages=["en"],
                warnings=["Scanned PDF processed via Gemini multimodal OCR (mocked)."],
            )

        async def analyze_notice(self, document_text: str, language: str = "en"):
            from app.schemas.notice import NoticeExtraction

            return NoticeExtraction(
                noticeType="public_notice",
                title="Ward 7 Road Maintenance",
                issuingAuthority="Ward 7 Office",
                location="Ward 7",
                summaryEn="Road maintenance notice for Ward 7.",
                summaryNe="वडा ७ सडक मर्मत सूचना।",
                keyPoints=["Maintenance starts next week."],
                missingFields=["budgetText", "deadline"],
                uncertainties=["Exact completion date is not stated."],
                sourcePages=[1],
            )

    repo = WardWiseRepository(str(db_path), str(upload_dir))
    app = create_app()
    from app.repositories.database import get_repository

    app.dependency_overrides[get_repository] = lambda: repo
    app.dependency_overrides[get_ai_bridge] = lambda: MockOcrBridge()

    blank_pdf = _build_pdf_bytes([""])
    with TestClient(app) as client:
        analyze_res = client.post(
            "/api/notices/analyze",
            files={"file": ("scanned_notice.pdf", blank_pdf, "application/pdf")},
            data={"language": "both", "sourceUrl": "https://example.gov.np/ward7.pdf"},
        )
        assert analyze_res.status_code == 200, analyze_res.text
        draft = analyze_res.json()
        assert draft["extractionMethod"] == "gemini_multimodal"

        pub_res = client.post(
            "/api/notices/publish",
            json={
                "draftId": draft["draftId"],
                "sourceUrl": draft["sourceUrl"],
                "fileName": draft["fileName"],
                "extraction": draft["extraction"],
            },
            headers={"X-Admin-Role": "demo-admin"},
        )
        assert pub_res.status_code == 201, pub_res.text
        notice_id = pub_res.json()["notice"]["id"]

        feed_res = client.get("/api/feed?type=official_source_notice")
        assert feed_res.status_code == 200
        post = feed_res.json()["items"][0]
        assert post["referenceId"] == notice_id
        assert post["metadata"]["missingFields"] == ["budgetText", "deadline"]
        assert post["metadata"]["uncertainties"] == ["Exact completion date is not stated."]

        detail_res = client.get(f"/api/notices/{notice_id}")
        assert detail_res.status_code == 200
        assert detail_res.json()["missingFields"] == ["budgetText", "deadline"]
