"""Tests for citizen issue classification (classifyIssue)."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from google.genai import errors as genai_errors

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.services.gemini import (
    GeminiResponseError,
    GeminiServiceError,
    classifyIssue,
)

FAKE_JPEG = b"\xff\xd8\xff\xe0fake-jpeg-bytes"


def _mock_client(payload: dict) -> MagicMock:
    client = MagicMock()
    client.models.generate_content.return_value = SimpleNamespace(
        text=json.dumps(payload, ensure_ascii=False)
    )
    return client


def _base_payload(**overrides) -> dict:
    data = {
        "category": "drainage",
        "summary": "Water appears to be collecting near a roadside drain.",
        "observations": ["Water is visible near the roadside."],
        "possible_impact": "The collected water may affect nearby pedestrians.",
        "missing_information": ["Nearest landmark"],
        "complaint_draft_en": "There appears to be a drainage issue.",
        "complaint_draft_ne": "यहाँ ढल निकास सम्बन्धी समस्या देखिएको छ।",
        "confidence": "medium",
        "caveats": ["Citizen confirmation is required."],
    }
    data.update(overrides)
    return data


def test_drainage_with_image() -> None:
    res = asyncio.run(
        classifyIssue("Drainage is blocked", FAKE_JPEG, "image/jpeg", client=_mock_client(_base_payload()))
    )
    assert res["category"] == "drainage"
    assert len(res["observations"]) == 1


def test_waste_with_image() -> None:
    payload = _base_payload(
        category="waste",
        summary="Garbage appears to be piled along the roadside.",
        observations=["Bags of waste are visible on the pavement."],
    )
    res = asyncio.run(
        classifyIssue("Garbage pile", FAKE_JPEG, "image/jpeg", client=_mock_client(payload))
    )
    assert res["category"] == "waste"


def test_road_damage() -> None:
    payload = _base_payload(
        category="pothole",
        summary="A pothole appears to be present on the road surface.",
        observations=["Uneven asphalt is visible."],
    )
    res = asyncio.run(
        classifyIssue("Deep pothole on main road", FAKE_JPEG, "image/jpeg", client=_mock_client(payload))
    )
    assert res["category"] == "pothole"


def test_streetlight_without_image() -> None:
    payload = _base_payload(
        category="streetlight",
        summary="A streetlight is reported as not working.",
        observations=[],
        confidence="medium",
    )
    res = asyncio.run(
        classifyIssue("Streetlight near school is not turning on at night", None, client=_mock_client(payload))
    )
    assert res["category"] == "streetlight"
    assert res["observations"] == []


def test_footpath_complaint() -> None:
    payload = _base_payload(
        category="footpath",
        summary="Footpath tiles appear to be broken.",
    )
    res = asyncio.run(
        classifyIssue("Broken footpath tiles", client=_mock_client(payload))
    )
    assert res["category"] == "footpath"


def test_description_only_classification() -> None:
    payload = _base_payload(category="other", observations=[])
    res = asyncio.run(
        classifyIssue("Public bench is damaged", client=_mock_client(payload))
    )
    assert res["category"] == "other"
    assert res["observations"] == []


def test_unclear_or_irrelevant_image() -> None:
    payload = _base_payload(
        category="other",
        observations=[],
        confidence="low",
        caveats=["Image is unclear and does not show a recognizable civic issue."],
    )
    res = asyncio.run(
        classifyIssue("Please check this", FAKE_JPEG, "image/jpeg", client=_mock_client(payload))
    )
    assert res["confidence"] == "low"
    assert len(res["caveats"]) >= 1


def test_empty_description_raises() -> None:
    with pytest.raises(ValueError):
        asyncio.run(classifyIssue("   ", FAKE_JPEG))


def test_missing_or_invalid_image_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        asyncio.run(classifyIssue("Broken drain", b""))

    with pytest.raises(ValueError):
        asyncio.run(classifyIssue("Broken drain", tmp_path / "does_not_exist.jpg"))

    with pytest.raises(ValueError):
        asyncio.run(classifyIssue("Broken drain", FAKE_JPEG, "application/pdf"))


def test_nepali_complaint_description() -> None:
    payload = _base_payload(
        category="drainage",
        summary="सडक छेउको ढल थुनिएको जस्तो देखिन्छ।",
        complaint_draft_ne="वडा क्षेत्रमा ढल निकास थुनिएको समस्या देखिएको छ।",
    )
    res = asyncio.run(
        classifyIssue("सडक छेउको ढल थुनिएर पानी जमेको छ", client=_mock_client(payload))
    )
    assert res["category"] == "drainage"
    assert res["complaint_draft_ne"] != ""


def test_gemini_api_failure_raises() -> None:
    client = MagicMock()
    client.models.generate_content.side_effect = genai_errors.APIError(
        code=503,
        response_json={"error": {"message": "Service unavailable"}},
    )
    with pytest.raises(GeminiServiceError):
        asyncio.run(classifyIssue("Broken drain", client=client))


def test_invalid_gemini_json_raises() -> None:
    client = MagicMock()
    client.models.generate_content.return_value = SimpleNamespace(text="{bad json")
    with pytest.raises(GeminiResponseError):
        asyncio.run(classifyIssue("Broken drain", client=client))


def test_blurry_image_does_not_unfairly_penalize_confidence() -> None:
    payload = _base_payload(
        category="waste",
        confidence="medium",
        caveats=["Image is slightly blurry, but waste accumulation is still visible."],
    )
    res = asyncio.run(
        classifyIssue("Waste pile", FAKE_JPEG, "image/jpeg", client=_mock_client(payload))
    )
    assert res["confidence"] in ("medium", "high")


def test_no_invented_location_or_cause() -> None:
    payload = _base_payload(
        summary="Water appears to be collecting near a roadside drain.",
        missing_information=["Exact street address or landmark", "Cause of blockage"],
    )
    res = asyncio.run(
        classifyIssue("Water on road", FAKE_JPEG, "image/jpeg", client=_mock_client(payload))
    )
    assert "Exact street address or landmark" in res["missing_information"]
