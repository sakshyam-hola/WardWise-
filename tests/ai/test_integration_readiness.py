"""Integration-readiness tests for the WardWise Gemini AI package."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import backend.app.services.gemini as gemini_pkg
from backend.app.services.gemini import (
    GeminiServiceError,
    IssueClassificationDetailedResult,
    IssueClassificationResult,
    NoticeAnalysisResult,
    NoticeQADetailedResult,
    NoticeQAResult,
    analyzeNotice,
    analyze_notice,
    answerNoticeQuestion,
    answer_notice_question,
    classifyIssue,
    classify_issue,
)


def _mock_client(payload: dict) -> MagicMock:
    client = MagicMock()
    client.models.generate_content.return_value = SimpleNamespace(
        text=json.dumps(payload, ensure_ascii=False)
    )
    return client


def test_public_exports_and_legacy_imports() -> None:
    for symbol in (
        analyzeNotice,
        answerNoticeQuestion,
        classifyIssue,
        analyze_notice,
        answer_notice_question,
        classify_issue,
        NoticeAnalysisResult,
        NoticeQAResult,
        NoticeQADetailedResult,
        IssueClassificationResult,
        IssueClassificationDetailedResult,
    ):
        assert symbol is not None
    assert "analyzeNotice" in gemini_pkg.__all__
    assert "answerNoticeQuestion" in gemini_pkg.__all__
    assert "classifyIssue" in gemini_pkg.__all__


def test_all_three_async_functions_awaitable_and_json_serializable() -> None:
    notice_client = _mock_client(
        {
            "noticeType": "tender",
            "title": "Road Repair",
            "issuingAuthority": "Ward 1",
            "publishedDate": None,
            "deadline": None,
            "projectName": None,
            "location": None,
            "budgetText": None,
            "tenderReference": None,
            "summaryEn": "Road repair notice.",
            "summaryNe": "सडक मर्मत सूचना।",
            "keyPoints": [],
            "missingFields": ["deadline"],
            "uncertainties": [],
            "sourcePages": [1],
        }
    )
    qa_client = _mock_client(
        {
            "answer": "The notice is about road repair.",
            "language": "en",
            "cannot_answer": False,
            "source_pages": [1],
            "source_sections": [],
            "supporting_excerpt": "Road Repair",
            "confidence": "high",
            "caveats": [],
        }
    )
    issue_client = _mock_client(
        {
            "category": "pothole",
            "summary": "Road surface appears damaged.",
            "observations": [],
            "possible_impact": "May affect vehicles.",
            "missing_information": ["Landmark"],
            "complaint_draft_en": "Road damage reported.",
            "complaint_draft_ne": "सडक क्षति भएको छ।",
            "confidence": "medium",
            "caveats": [],
        }
    )

    async def _run_all():
        r1 = await analyzeNotice("Road Repair", language="en", client=notice_client)
        r2 = await answerNoticeQuestion("Road Repair", "What is this about?", client=qa_client)
        r3 = await classifyIssue("Pothole on road", client=issue_client)
        return r1, r2, r3

    r1, r2, r3 = asyncio.run(_run_all())
    assert json.dumps(r1)
    assert json.dumps(r2)
    assert json.dumps(r3)


def test_failure_in_one_function_does_not_affect_others() -> None:
    failing_client = MagicMock()
    failing_client.models.generate_content.side_effect = RuntimeError("network down")

    with pytest.raises(GeminiServiceError):
        asyncio.run(analyzeNotice("Some notice", client=failing_client))

    ok_client = _mock_client(
        {
            "category": "waste",
            "summary": "Waste accumulation reported.",
            "observations": [],
            "possible_impact": "",
            "missing_information": [],
            "complaint_draft_en": "Waste issue.",
            "complaint_draft_ne": "फोहोर समस्या।",
            "confidence": "medium",
            "caveats": [],
        }
    )
    res = asyncio.run(classifyIssue("Garbage on street", client=ok_client))
    assert res["category"] == "waste"
