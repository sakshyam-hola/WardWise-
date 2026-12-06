"""API integration tests for WardWise backend endpoints."""

import sys
from pathlib import Path
from typing import Optional

import pytest
from fastapi.testclient import TestClient

# Ensure backend/ is on sys.path for imports
BACKEND_ROOT = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import Settings, get_settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.repositories.database import WardWiseRepository, get_repository  # noqa: E402
from app.schemas.issue import IssueAnalysisResponse, IssueCategory, IssueConfidence  # noqa: E402
from app.schemas.notice import NoticeExtraction, NoticeFileExtraction, SourcePage  # noqa: E402
from app.schemas.question import NoticeEvidence  # noqa: E402
from app.services.ai_client import (  # noqa: E402
    AIServiceBadRequestError,
    AIServiceExecutionError,
    AIServiceUnavailableError,
    GeminiServiceBridge,
    get_ai_bridge,
)
from app.services.documents.pdf_parser import DocumentProcessingError, extract_pdf_text  # noqa: E402


def _build_pdf_bytes(pages_text: list[str]) -> bytes:
    """Build a valid multi-page PDF byte payload with extractable text."""
    objects: list[bytes] = []
    # 1: Catalog, 2: Pages, 3: Font
    page_obj_ids = []
    next_id = 4

    for _ in pages_text:
        page_obj_ids.append(next_id)
        next_id += 2  # page + content stream

    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids_str}] /Count {len(pages_text)} >>\nendobj\n".encode())
    objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")

    for idx, text in enumerate(pages_text):
        page_id = page_obj_ids[idx]
        content_id = page_id + 1
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT\n/F1 12 Tf\n72 720 Td\n({escaped}) Tj\nET\n".encode("latin-1", errors="replace")
        page_obj = (
            f"{page_id} 0 obj\n"
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>\n"
            f"endobj\n"
        ).encode()
        content_obj = (
            f"{content_id} 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode()
            + stream
            + b"endstream\nendobj\n"
        )
        objects.append(page_obj)
        objects.append(content_obj)

    header = b"%PDF-1.4\n"
    body = bytearray()
    offsets = [0]
    current_offset = len(header)
    for obj in objects:
        offsets.append(current_offset)
        body.extend(obj)
        current_offset += len(obj)

    xref_offset = len(header) + len(body)
    xref_lines = [f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode()]
    for off in offsets[1:]:
        xref_lines.append(f"{off:010d} 00000 n \n".encode())

    trailer = (
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n"
    ).encode()
    return header + bytes(body) + b"".join(xref_lines) + trailer


class FakeGeminiBridge(GeminiServiceBridge):
    """Deterministic test double simulating Member 2's Gemini service functions."""

    def __init__(self, mode: str = "ok") -> None:
        self.mode = mode
        self.last_notice_text: Optional[str] = None
        self.last_qa_context: Optional[str] = None
        self.last_image_bytes: Optional[bytes] = None

    async def extract_notice_from_file(
        self,
        file_bytes: bytes,
        mime_type: str,
        filename: Optional[str] = None,
    ) -> NoticeFileExtraction:
        if self.mode == "unavailable":
            raise AIServiceUnavailableError("Gemini service not configured")
        if self.mode == "error":
            raise AIServiceExecutionError("Upstream Gemini failure")
        if mime_type == "application/pdf":
            try:
                parsed = extract_pdf_text(file_bytes)
            except DocumentProcessingError as exc:
                raise AIServiceBadRequestError(str(exc)) from exc
            return NoticeFileExtraction(
                extractedText=parsed.formatted_text,
                pageCount=parsed.page_count,
                pages=parsed.pages,
                extractionMethod="pypdf",
                detectedLanguages=["en"],
                warnings=[],
            )
        return NoticeFileExtraction(
            extractedText="[Page 1]\nExtracted image notice text.",
            pageCount=1,
            pages=[SourcePage(page=1, text="Extracted image notice text.")],
            extractionMethod="gemini_vision",
            detectedLanguages=["en"],
            warnings=[],
        )

    async def analyze_notice(self, document_text: str, language: str = "en") -> NoticeExtraction:
        self.last_notice_text = document_text
        if self.mode == "unavailable":
            raise AIServiceUnavailableError("Gemini service not configured")
        if self.mode == "error":
            raise AIServiceExecutionError("Upstream Gemini failure")
        return NoticeExtraction(
            noticeType="tender",
            title="Ward 4 Drainage Upgrade Tender",
            issuingAuthority="Kathmandu Metropolitan City Ward 4",
            publishedDate="2026-12-01",
            deadline="2026-12-20",
            projectName="Ward 4 Drainage Upgrade",
            location="Ward 4, Kathmandu",
            budgetText=None,
            tenderReference="KMC-W4-2083-01",
            summaryEn="Invitation for bids to upgrade roadside drainage in Ward 4.",
            summaryNe="वडा ४ मा सडक किनारको ढल स्तरोन्नति सम्बन्धी बोलपत्र सूचना।",
            keyPoints=["Submission deadline is 2026-12-20"],
            missingFields=["budgetText"],
            uncertainties=[],
            sourcePages=[1, 2],
        )

    async def answer_notice_question(self, document_text: str, question: str):
        self.last_qa_context = document_text
        if self.mode == "error":
            raise AIServiceExecutionError("Gemini Q&A timeout")
        if "budget" in question.lower():
            return (
                "The source document does not specify this.",
                True,
                [],
            )
        return (
            "The submission deadline is December 20, 2026 as stated on page 2.",
            False,
            [NoticeEvidence(page=2, quote="Submission deadline is December 20, 2026")],
        )

    async def classify_issue(self, description: str, image: Optional[bytes] = None) -> IssueAnalysisResponse:
        self.last_image_bytes = image
        if self.mode == "error":
            raise AIServiceExecutionError("Gemini vision error")
        return IssueAnalysisResponse(
            category=IssueCategory.POTHOLE,
            summary="Reported pothole on local road requiring inspection.",
            missingDetails=["Exact house number or GPS pin"],
            confidence=IssueConfidence.MEDIUM,
            caveats=["Unverified citizen report; not an official municipal assessment."],
        )


@pytest.fixture()
def test_env(tmp_path: Path):
    """Create an isolated FastAPI TestClient with temp SQLite DB and uploads dir."""
    settings = Settings(
        DATABASE_PATH=str(tmp_path / "test_wardwise.db"),
        UPLOAD_DIR=str(tmp_path / "uploads"),
        DEMO_ADMIN_TOKEN="test-demo-token",
        MAX_PDF_SIZE_MB=1,
        MAX_IMAGE_SIZE_MB=1,
    )
    repo = WardWiseRepository(settings.DATABASE_PATH, settings.UPLOAD_DIR)
    fake_ai = FakeGeminiBridge()

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_repository] = lambda: repo
    app.dependency_overrides[get_ai_bridge] = lambda: fake_ai

    with TestClient(app) as client:
        yield client, repo, fake_ai


def test_health_check(test_env):
    client, _, _ = test_env
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"


def test_notice_analyze_publish_feed_and_qa_flow(test_env):
    client, _, fake_ai = test_env
    pdf_bytes = _build_pdf_bytes([
        "Kathmandu Metropolitan City Ward 4 Public Tender Notice for Drainage Upgrade.",
        "Submission deadline is December 20, 2026 at the Ward 4 office.",
    ])

    # 1. Analyze PDF (draft only, not published)
    res = client.post(
        "/api/notices/analyze",
        files={"file": ("ward4_notice.pdf", pdf_bytes, "application/pdf")},
        data={"language": "en", "sourceUrl": "https://example.gov.np/notice.pdf"},
    )
    assert res.status_code == 200, res.text
    draft = res.json()
    assert draft["status"] == "draft_for_review"
    assert draft["pageCount"] == 2
    assert "[Page 1]" in (fake_ai.last_notice_text or "")
    assert "[Page 2]" in (fake_ai.last_notice_text or "")
    doc_id = draft["documentId"]

    # Feed must still be empty before admin publish
    feed_before = client.get("/api/feed").json()
    assert feed_before["total"] == 0

    # 2. Publish requires demo-admin token
    publish_payload = {
        "documentId": doc_id,
        "noticeType": draft["extraction"]["noticeType"],
        "title": draft["extraction"]["title"],
        "issuingAuthority": draft["extraction"]["issuingAuthority"],
        "publishedDate": draft["extraction"]["publishedDate"],
        "deadline": draft["extraction"]["deadline"],
        "projectName": draft["extraction"]["projectName"],
        "location": draft["extraction"]["location"],
        "summaryEn": draft["extraction"]["summaryEn"],
        "summaryNe": draft["extraction"]["summaryNe"],
        "keyPoints": draft["extraction"]["keyPoints"],
        "sourcePages": draft["extraction"]["sourcePages"],
        "sourceUrl": draft["sourceUrl"],
    }
    unauth = client.post("/api/notices/publish", json=publish_payload)
    assert unauth.status_code == 401

    wrong_auth = client.post(
        "/api/notices/publish",
        json=publish_payload,
        headers={"X-Demo-Admin-Token": "wrong-token"},
    )
    assert wrong_auth.status_code == 403

    pub = client.post(
        "/api/notices/publish",
        json=publish_payload,
        headers={"X-Demo-Admin-Token": "test-demo-token"},
    )
    assert pub.status_code == 201, pub.text
    pub_data = pub.json()
    notice_id = pub_data["notice"]["id"]
    assert pub_data["notice"]["isVerifiedGovernment"] is False
    assert pub_data["notice"]["isAiSummary"] is True

    # 3. Feed now includes the notice
    feed_notices = client.get("/api/feed?filter=notices").json()
    assert feed_notices["total"] == 1
    assert feed_notices["items"][0]["postType"] == "official_source_notice"
    assert feed_notices["items"][0]["referenceId"] == notice_id

    # 4. Notice-grounded Q&A uses only this notice's extracted text
    qa = client.post(
        f"/api/notices/{notice_id}/ask",
        json={"question": "When is the submission deadline?"},
    )
    assert qa.status_code == 200, qa.text
    qa_data = qa.json()
    assert qa_data["cannotAnswer"] is False
    assert qa_data["evidence"][0]["page"] == 2
    assert "December 20, 2026" in (fake_ai.last_qa_context or "")

    # Unanswerable question handling
    qa_missing = client.post(
        f"/api/notices/{notice_id}/ask",
        json={"question": "What is the exact budget?"},
    )
    assert qa_missing.status_code == 200
    assert qa_missing.json()["cannotAnswer"] is True


def test_invalid_and_scanned_pdf_rejected(test_env):
    client, _, _ = test_env

    # Non-PDF extension
    res = client.post(
        "/api/notices/analyze",
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert res.status_code == 400

    # Invalid PDF signature with .pdf extension
    res2 = client.post(
        "/api/notices/analyze",
        files={"file": ("fake.pdf", b"not a real pdf", "application/pdf")},
    )
    assert res2.status_code == 400

    # Valid PDF structure but blank/scanned (no extractable text)
    blank_pdf = _build_pdf_bytes([""])
    res3 = client.post(
        "/api/notices/analyze",
        files={"file": ("scanned.pdf", blank_pdf, "application/pdf")},
    )
    assert res3.status_code == 422
    assert "scanned" in res3.json()["detail"].lower()


def test_citizen_issue_analyze_confirm_and_feed_filtering(test_env):
    client, _, fake_ai = test_env
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32

    # 1. Analyze issue with optional PNG photo (does not create a report yet)
    res = client.post(
        "/api/issues/analyze",
        data={"description": "Deep pothole near Ward 4 main chowk"},
        files={"image": ("pothole.png", png_bytes, "image/png")},
    )
    assert res.status_code == 200, res.text
    analysis = res.json()
    assert analysis["category"] == "pothole"
    assert analysis["imageRef"] is not None
    assert fake_ai.last_image_bytes == png_bytes

    # Feed must still be empty before citizen confirmation
    assert client.get("/api/feed").json()["total"] == 0

    # 2. Unconfirmed issue submission is rejected
    unconfirmed = client.post(
        "/api/issues",
        json={
            "description": "Deep pothole near Ward 4 main chowk",
            "category": "pothole",
            "citizenConfirmed": False,
        },
    )
    assert unconfirmed.status_code == 400

    # 3. Citizen-confirmed issue saves with status=awaiting_review and is held from feed until approved
    created = client.post(
        "/api/issues",
        json={
            "description": "Deep pothole near Ward 4 main chowk",
            "category": "pothole",
            "summary": analysis["summary"],
            "ward": "Ward 4",
            "landmark": "Main Chowk",
            "imageRef": analysis["imageRef"],
            "citizenConfirmed": True,
        },
    )
    assert created.status_code == 201, created.text
    report = created.json()["report"]
    assert report["id"].startswith("issue_")
    assert report["status"] == "awaiting_review"
    assert report["hasImage"] is True
    # Ensure internal storage path is never exposed
    assert "imageStoragePath" not in report
    assert "image_storage_path" not in report

    # Pending report must not appear in public feed before admin approval
    assert client.get("/api/feed?filter=all").json()["total"] == 0

    # Approve via admin moderation
    mod = client.post(
        f"/api/issues/{report['id']}/moderate",
        json={"action": "approve"},
        headers={"X-Demo-Admin-Token": "test-demo-token"},
    )
    assert mod.status_code == 200, mod.text
    assert mod.json()["report"]["status"] == "approved"

    # 4. Feed filtering after approval
    all_feed = client.get("/api/feed?filter=all").json()
    assert all_feed["total"] == 1
    assert all_feed["items"][0]["postType"] == "citizen_issue_report"

    reports_feed = client.get("/api/feed?filter=citizen_reports").json()
    assert reports_feed["total"] == 1

    notices_feed = client.get("/api/feed?filter=notices").json()
    assert notices_feed["total"] == 0


def test_ai_failures_return_clear_errors(test_env):
    client, _, fake_ai = test_env
    pdf_bytes = _build_pdf_bytes(["Sample Ward 4 public notice with enough text for extraction."])

    fake_ai.mode = "unavailable"
    res_unavail = client.post(
        "/api/notices/analyze",
        files={"file": ("notice.pdf", pdf_bytes, "application/pdf")},
    )
    assert res_unavail.status_code == 503

    fake_ai.mode = "error"
    res_err = client.post(
        "/api/notices/analyze",
        files={"file": ("notice.pdf", pdf_bytes, "application/pdf")},
    )
    assert res_err.status_code == 502


def test_persistence_across_restart_and_notice_qa_isolation(tmp_path: Path):
    """Verify SQLite persistence across repo restart and strict per-notice Q&A context isolation."""
    db_path = str(tmp_path / "persist.db")
    upload_dir = str(tmp_path / "uploads")
    settings = Settings(
        DATABASE_PATH=db_path,
        UPLOAD_DIR=upload_dir,
        DEMO_ADMIN_TOKEN="test-demo-token",
    )
    fake_ai = FakeGeminiBridge()

    def make_client():
        repo = WardWiseRepository(db_path, upload_dir)
        app = create_app()
        app.dependency_overrides[get_settings] = lambda: settings
        app.dependency_overrides[get_repository] = lambda: repo
        app.dependency_overrides[get_ai_bridge] = lambda: fake_ai
        return TestClient(app)

    with make_client() as client1:
        pdf_a = _build_pdf_bytes(["Notice A: Ward 1 Water Pipeline Project."])
        pdf_b = _build_pdf_bytes(["Notice B: Ward 9 Solar Streetlight Tender."])

        draft_a = client1.post(
            "/api/notices/analyze",
            files={"file": ("notice_a.pdf", pdf_a, "application/pdf")},
        ).json()
        draft_b = client1.post(
            "/api/notices/analyze",
            files={"file": ("notice_b.pdf", pdf_b, "application/pdf")},
        ).json()

        pub_a = client1.post(
            "/api/notices/publish",
            json={
                "documentId": draft_a["documentId"],
                "noticeType": "notice",
                "title": "Notice A",
                "summaryEn": "Summary A",
            },
            headers={"Authorization": "Bearer test-demo-token"},
        )
        assert pub_a.status_code == 201
        notice_a_id = pub_a.json()["notice"]["id"]

        pub_b = client1.post(
            "/api/notices/publish",
            json={
                "documentId": draft_b["documentId"],
                "noticeType": "tender",
                "title": "Notice B",
                "summaryEn": "Summary B",
            },
            headers={"X-Demo-Admin-Token": "test-demo-token"},
        )
        assert pub_b.status_code == 201
        notice_b_id = pub_b.json()["notice"]["id"]

    # Simulate backend restart with a fresh repository instance on the same DB
    with make_client() as client2:
        feed = client2.get("/api/feed?filter=notices").json()
        assert feed["total"] == 2

        detail_a = client2.get(f"/api/notices/{notice_a_id}")
        assert detail_a.status_code == 200
        assert detail_a.json()["documentId"] == draft_a["documentId"]

        # Q&A on Notice A must only pass Notice A's text, never Notice B's
        qa_a = client2.post(
            f"/api/notices/{notice_a_id}/ask",
            json={"question": "What is this notice about?"},
        )
        assert qa_a.status_code == 200
        assert "Water Pipeline" in (fake_ai.last_qa_context or "")
        assert "Solar Streetlight" not in (fake_ai.last_qa_context or "")

        # Q&A on Notice B must only pass Notice B's text
        qa_b = client2.post(
            f"/api/notices/{notice_b_id}/ask",
            json={"question": "What is this notice about?"},
        )
        assert qa_b.status_code == 200
        assert "Solar Streetlight" in (fake_ai.last_qa_context or "")
        assert "Water Pipeline" not in (fake_ai.last_qa_context or "")


def test_security_limits_and_no_public_image_access(test_env):
    """Verify URL validation, size limits, invalid image rejection, and no public image serving."""
    client, _, _ = test_env

    # Invalid sourceUrl scheme rejected
    pdf_bytes = _build_pdf_bytes(["Valid notice text for URL validation test."])
    bad_url = client.post(
        "/api/notices/analyze",
        files={"file": ("notice.pdf", pdf_bytes, "application/pdf")},
        data={"sourceUrl": "file:///etc/passwd"},
    )
    assert bad_url.status_code == 422

    # Oversized PDF (> 1 MB in test_env) rejected with 413
    oversized_pdf = b"%PDF-1.4\n" + b"0" * (1024 * 1024 + 64)
    too_big_pdf = client.post(
        "/api/notices/analyze",
        files={"file": ("big.pdf", oversized_pdf, "application/pdf")},
    )
    assert too_big_pdf.status_code == 413

    # Invalid image signature rejected
    bad_img = client.post(
        "/api/issues/analyze",
        data={"description": "Broken streetlight near Ward 2"},
        files={"image": ("fake.png", b"not-a-png", "image/png")},
    )
    assert bad_img.status_code == 400

    # Valid PNG stored privately; no public static route serves it
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    ok_img = client.post(
        "/api/issues/analyze",
        data={"description": "Broken streetlight near Ward 2"},
        files={"image": ("light.png", png_bytes, "image/png")},
    )
    assert ok_img.status_code == 200
    image_ref = ok_img.json()["imageRef"]
    assert client.get(f"/uploads/issues/{image_ref}").status_code == 404
    assert client.get(f"/api/issues/images/{image_ref}").status_code == 404


def test_member1_frontend_adapter_contracts(test_env):
    """Verify exact Member 1 frontend adapter payloads and headers across all 6 endpoints."""
    client, _, _ = test_env
    pdf_bytes = _build_pdf_bytes([
        "Kathmandu Ward 5 Drinking Water Pipe Replacement Tender Notice.",
        "Section 3: Bids must be submitted before 2026-12-28.",
    ])

    # 1. Analyze returns draftId + fileName + sourceUrl + extraction
    draft = client.post(
        "/api/notices/analyze",
        files={"file": ("water_tender.pdf", pdf_bytes, "application/pdf")},
        data={"sourceUrl": "https://example.gov.np/water-tender.pdf"},
    )
    assert draft.status_code == 200
    draft_json = draft.json()
    assert "draftId" in draft_json
    assert draft_json["fileName"] == "water_tender.pdf"
    assert draft_json["sourceUrl"] == "https://example.gov.np/water-tender.pdf"
    assert "extraction" in draft_json

    # 2. Verify X-Admin-Role alone cannot bypass token auth (401) and bad token returns 403
    unauth_pub = client.post(
        "/api/notices/publish",
        json={
            "draftId": draft_json["draftId"],
            "sourceUrl": draft_json["sourceUrl"],
            "fileName": draft_json["fileName"],
            "extraction": draft_json["extraction"],
        },
        headers={"X-Admin-Role": "demo-admin"},
    )
    assert unauth_pub.status_code == 401

    bad_pub = client.post(
        "/api/notices/publish",
        json={
            "draftId": draft_json["draftId"],
            "sourceUrl": draft_json["sourceUrl"],
            "fileName": draft_json["fileName"],
            "extraction": draft_json["extraction"],
        },
        headers={"X-Demo-Admin-Token": "wrong-token"},
    )
    assert bad_pub.status_code == 403

    # 2b. Publish accepts { draftId, sourceUrl, fileName, extraction } with valid X-Demo-Admin-Token
    pub = client.post(
        "/api/notices/publish",
        json={
            "draftId": draft_json["draftId"],
            "sourceUrl": draft_json["sourceUrl"],
            "fileName": draft_json["fileName"],
            "extraction": draft_json["extraction"],
        },
        headers={"X-Demo-Admin-Token": "test-demo-token"},
    )
    assert pub.status_code == 201, pub.text
    pub_json = pub.json()
    assert "item" in pub_json
    assert pub_json["item"]["isVerifiedGovernment"] is False
    notice_id = pub_json["item"]["id"]

    # 3. Ask returns { answer, cannotAnswer, evidence } with page/quote/optional section
    qa = client.post(
        f"/api/notices/{notice_id}/ask",
        json={"question": "What is the deadline?"},
    )
    assert qa.status_code == 200
    qa_json = qa.json()
    assert {"answer", "cannotAnswer", "evidence"}.issubset(qa_json.keys())

    # 4. Issue analyze accepts description + location + optional image
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    issue_an = client.post(
        "/api/issues/analyze",
        data={"description": "Blocked drain overflowing onto road", "location": "Ward 5 Chowk"},
        files={"image": ("drain.png", png_bytes, "image/png")},
    )
    assert issue_an.status_code == 200
    an_json = issue_an.json()
    assert an_json["category"] in {
        "pothole", "drainage", "waste", "streetlight", "footpath", "water_supply", "other"
    }

    # 5. Issue submit accepts multipart/form-data with confirmedByCitizen, location, ward, aiSummary, image
    issue_sub = client.post(
        "/api/issues",
        data={
            "description": "Blocked drain overflowing onto road",
            "location": "Ward 5 Chowk",
            "category": "drainage",
            "confirmedByCitizen": "true",
            "ward": "Ward 5",
            "aiSummary": an_json["summary"],
        },
        files={"image": ("drain.png", png_bytes, "image/png")},
    )
    assert issue_sub.status_code == 201, issue_sub.text
    sub_json = issue_sub.json()
    rep = sub_json["report"]
    assert rep["status"] == "awaiting_review"
    assert rep["hasImage"] is True
    assert sub_json["item"] is None
    assert sub_json["feedPostId"] is None

    # Approve the report so it enters the public feed
    mod = client.post(
        f"/api/issues/{rep['id']}/moderate",
        json={"action": "approve"},
        headers={"X-Demo-Admin-Token": "test-demo-token"},
    )
    assert mod.status_code == 200, mod.text
    mod_json = mod.json()
    item = mod_json["item"]
    assert item["id"] == mod_json["feedPostId"]
    assert item["postType"] == "citizen_issue_report"
    assert item["referenceId"] == rep["id"]
    assert item["status"] == "approved"
    assert item["isVerifiedGovernment"] is False
    assert item["metadata"]["ward"] == "Ward 5"
    assert item["metadata"]["description"] == "Blocked drain overflowing onto road"
    assert item["metadata"]["imageRef"].startswith("img_")

    # 6. Feed returns { items: [...] } containing both notice and approved citizen report
    feed = client.get("/api/feed").json()
    assert len(feed["items"]) == 2
    feed_issue = next(p for p in feed["items"] if p["postType"] == "citizen_issue_report")
    assert feed_issue == item


def test_feed_type_ward_and_backward_compatible_filters(test_env):
    """Verify type, ward, combined type+ward, invalid type, and filter/postType compatibility."""
    client, _, _ = test_env

    # Publish 1 notice in Ward 4
    pdf_bytes = _build_pdf_bytes(["Ward 4 Road Repair Notice for upcoming monsoon season."])
    draft = client.post(
        "/api/notices/analyze",
        files={"file": ("ward4.pdf", pdf_bytes, "application/pdf")},
    ).json()
    client.post(
        "/api/notices/publish",
        json={"draftId": draft["draftId"], "extraction": draft["extraction"]},
        headers={"X-Demo-Admin-Token": "test-demo-token"},
    )

    # Create 2 citizen reports: Ward 4 and Ward 7
    r1 = client.post(
        "/api/issues",
        json={
            "description": "Pothole near Ward 4 school",
            "category": "pothole",
            "ward": "Ward 4",
            "locationText": "School Road",
            "citizenConfirmed": True,
        },
    ).json()["report"]["id"]
    r2 = client.post(
        "/api/issues",
        json={
            "description": "Broken streetlight in Ward 7",
            "category": "streetlight",
            "ward": "Ward 7",
            "locationText": "Temple Chowk",
            "citizenConfirmed": True,
        },
    ).json()["report"]["id"]

    for rid in (r1, r2):
        mod = client.post(
            f"/api/issues/{rid}/moderate",
            json={"action": "approve"},
            headers={"X-Demo-Admin-Token": "test-demo-token"},
        )
        assert mod.status_code == 200

    # type filtering
    assert client.get("/api/feed?type=all").json()["total"] == 3
    assert client.get("/api/feed?type=notices").json()["total"] == 1
    assert client.get("/api/feed?type=official_source_notice").json()["total"] == 1
    assert client.get("/api/feed?type=citizen_reports").json()["total"] == 2
    assert client.get("/api/feed?type=citizen_issue_report").json()["total"] == 2

    # ward filtering
    ward4_feed = client.get("/api/feed?ward=Ward%204").json()
    assert ward4_feed["total"] == 2
    assert ward4_feed["wardFilter"] == "Ward 4"

    ward7_feed = client.get("/api/feed?ward=Ward%207").json()
    assert ward7_feed["total"] == 1
    assert ward7_feed["items"][0]["metadata"]["ward"] == "Ward 7"

    # Combined type + ward filtering
    combined = client.get("/api/feed?type=citizen_reports&ward=Ward%204").json()
    assert combined["total"] == 1
    assert combined["items"][0]["postType"] == "citizen_issue_report"
    assert combined["items"][0]["metadata"]["ward"] == "Ward 4"

    # Backward-compatible filter & postType
    assert client.get("/api/feed?filter=notices").json()["total"] == 1
    assert client.get("/api/feed?postType=citizen_issue_report").json()["total"] == 2

    # Precedence: type overrides filter/postType
    precedence = client.get("/api/feed?type=notices&filter=citizen_reports").json()
    assert precedence["total"] == 1
    assert precedence["items"][0]["postType"] == "official_source_notice"

    # Invalid type returns 422
    invalid = client.get("/api/feed?type=unknown_type")
    assert invalid.status_code == 422


def test_production_admin_auth_fails_closed(test_env):
    """In APP_ENV=production, X-Admin-Role: demo-admin must be rejected and default token rejected."""
    client, repo, _ = test_env
    pdf_bytes = _build_pdf_bytes(["Ward 2 Public Notice for Road Maintenance."])
    draft = client.post(
        "/api/notices/analyze",
        files={"file": ("ward2.pdf", pdf_bytes, "application/pdf")},
    ).json()
    payload = {"draftId": draft["draftId"], "extraction": draft["extraction"]}

    prod_settings = Settings(
        APP_ENV="production",
        DATABASE_PATH=repo.database_path,
        UPLOAD_DIR=str(repo.upload_dir),
        DEMO_ADMIN_TOKEN="strong-prod-token-123",
    )
    client.app.dependency_overrides[get_settings] = lambda: prod_settings

    # X-Admin-Role alone must fail closed (401)
    res_role = client.post(
        "/api/notices/publish",
        json=payload,
        headers={"X-Admin-Role": "demo-admin"},
    )
    assert res_role.status_code == 401

    # Default demo token in production must fail closed (503)
    default_prod_settings = Settings(
        APP_ENV="production",
        DATABASE_PATH=repo.database_path,
        UPLOAD_DIR=str(repo.upload_dir),
        DEMO_ADMIN_TOKEN="wardwise-demo-admin-token",
    )
    client.app.dependency_overrides[get_settings] = lambda: default_prod_settings
    res_default = client.post(
        "/api/notices/publish",
        json=payload,
        headers={"X-Demo-Admin-Token": "wardwise-demo-admin-token"},
    )
    assert res_default.status_code == 503

    # Valid non-default token succeeds
    client.app.dependency_overrides[get_settings] = lambda: prod_settings
    res_ok = client.post(
        "/api/notices/publish",
        json=payload,
        headers={"X-Demo-Admin-Token": "strong-prod-token-123"},
    )
    assert res_ok.status_code == 201


def test_moderation_security_and_workflow(test_env):
    """Verify moderation auth, image protection, idempotent approval, rejection, and history counts."""
    client, _, _ = test_env
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32

    # Submit 2 citizen reports with photos
    r1 = client.post(
        "/api/issues",
        data={
            "description": "Large pothole near Ward 2 clinic",
            "location": "Ward 2 Clinic Road",
            "category": "pothole",
            "confirmedByCitizen": "true",
            "ward": "Ward 2",
        },
        files={"image": ("pothole.png", png_bytes, "image/png")},
    ).json()["report"]["id"]

    r2 = client.post(
        "/api/issues",
        data={
            "description": "Spam or duplicate test report",
            "location": "Ward 3",
            "category": "other",
            "confirmedByCitizen": "true",
            "ward": "Ward 3",
        },
        files={"image": ("other.png", png_bytes, "image/png")},
    ).json()["report"]["id"]

    # 1. Anonymous and X-Admin-Role-only requests are rejected on all moderation endpoints
    for method, url, kwargs in [
        ("GET", "/api/issues/pending", {}),
        ("GET", "/api/issues/moderation", {}),
        ("POST", f"/api/issues/{r1}/moderate", {"json": {"action": "approve"}}),
    ]:
        assert client.request(method, url, **kwargs).status_code == 401
        assert client.request(
            method, url, headers={"X-Admin-Role": "demo-admin"}, **kwargs
        ).status_code == 401
        assert client.request(
            method, url, headers={"X-Demo-Admin-Token": "wrong-token"}, **kwargs
        ).status_code == 403

    # 2. Private report images for pending reports are protected
    assert client.get(f"/api/issues/{r1}/image").status_code == 401
    assert client.get(
        f"/api/issues/{r1}/image", headers={"X-Demo-Admin-Token": "wrong-token"}
    ).status_code == 403
    assert client.get(
        f"/api/issues/{r1}/image", headers={"X-Demo-Admin-Token": "test-demo-token"}
    ).status_code == 200

    # 3. Pending reports never appear in public feed
    assert client.get("/api/feed").json()["total"] == 0

    # 4. Approve r1 twice -> idempotent, no duplicate feed entries, image becomes public
    a1 = client.post(
        f"/api/issues/{r1}/moderate",
        json={"action": "approve"},
        headers={"X-Demo-Admin-Token": "test-demo-token"},
    )
    assert a1.status_code == 200
    a2 = client.post(
        f"/api/issues/{r1}/moderate",
        json={"action": "approve"},
        headers={"X-Demo-Admin-Token": "test-demo-token"},
    )
    assert a2.status_code == 200
    assert a1.json()["feedPostId"] == a2.json()["feedPostId"]
    assert client.get("/api/feed").json()["total"] == 1
    assert client.get(f"/api/issues/{r1}/image").status_code == 200

    # 5. Reject r2 with reason -> stays hidden from feed and image stays protected
    rej = client.post(
        f"/api/issues/{r2}/moderate",
        json={"action": "reject", "reason": "Insufficient location detail"},
        headers={"X-Demo-Admin-Token": "test-demo-token"},
    )
    assert rej.status_code == 200
    rej_report = rej.json()["report"]
    assert rej_report["status"] == "rejected"
    assert rej_report["rejectionReason"] == "Insufficient location detail"
    assert rej_report["moderatedAt"] is not None
    assert client.get("/api/feed").json()["total"] == 1
    assert client.get(f"/api/issues/{r2}/image").status_code == 401

    # 6. Moderation history and counts
    mod_list = client.get(
        "/api/issues/moderation",
        headers={"X-Demo-Admin-Token": "test-demo-token"},
    )
    assert mod_list.status_code == 200
    body = mod_list.json()
    assert body["stats"] == {"pending": 0, "approved": 1, "rejected": 1, "total": 2}
    assert len(body["items"]) == 2





