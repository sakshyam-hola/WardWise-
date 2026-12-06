"""Citizen issue classification service using Gemini structured output."""

from __future__ import annotations

import asyncio
import mimetypes
from pathlib import Path
from typing import Any, BinaryIO, Literal

from google import genai
from google.genai import types as genai_types
from pydantic import BaseModel, Field

from .gemini_service import generate_structured_content
from .prompts import (
    ISSUE_CLASSIFICATION_DETAILED_SYSTEM_INSTRUCTION,
    ISSUE_CLASSIFICATION_SYSTEM_INSTRUCTION,
    build_issue_classification_prompt,
)

MAX_ISSUE_DESCRIPTION_CHARS = 10_000
SUPPORTED_IMAGE_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/heic",
    "image/heif",
}

IssueCategory = Literal[
    "pothole",
    "drainage",
    "waste",
    "streetlight",
    "footpath",
    "water_supply",
    "other",
]


class IssueClassificationResult(BaseModel):
    """Structured issue classification result matching the WardWise README data contract."""

    category: IssueCategory
    summary: str
    missingDetails: list[str] = Field(default_factory=list)
    confidence: Literal["low", "medium", "high"]
    caveats: list[str] = Field(default_factory=list)


def classify_issue(
    description: str,
    image_bytes: bytes | None = None,
    mime_type: str | None = None,
    *,
    client: genai.Client | None = None,
    model: str | None = None,
) -> dict:
    """Classify a citizen-reported local issue from description and optional image.

    Args:
        description: Citizen's text description of the local issue.
        image_bytes: Optional raw bytes of an attached photo.
        mime_type: MIME type of image_bytes (e.g., 'image/jpeg', 'image/png').
        client: Optional pre-configured Gemini client (useful for testing).
        model: Optional Gemini model ID override.

    Returns:
        Dictionary conforming to IssueClassificationResult.
    """
    if not description or not description.strip():
        raise ValueError("description must not be empty.")

    if image_bytes is not None and not mime_type:
        raise ValueError("mime_type is required when image_bytes is provided.")

    prompt = build_issue_classification_prompt(description=description)
    contents: Any
    if image_bytes is not None:
        image_part = genai_types.Part.from_bytes(
            data=image_bytes,
            mime_type=mime_type,
        )
        contents = [prompt, image_part]
    else:
        contents = prompt

    result = generate_structured_content(
        contents=contents,
        schema=IssueClassificationResult,
        system_instruction=ISSUE_CLASSIFICATION_SYSTEM_INSTRUCTION,
        client=client,
        model=model,
    )
    return result.model_dump()


DetailedIssueCategory = Literal[
    "pothole",
    "road",
    "drainage",
    "waste",
    "streetlight",
    "footpath",
    "water_supply",
    "other",
]


class IssueClassificationDetailedResult(BaseModel):
    """Detailed bilingual issue classification result."""

    category: DetailedIssueCategory
    summary: str
    observations: list[str] = Field(default_factory=list)
    possible_impact: str = ""
    missing_information: list[str] = Field(default_factory=list)
    complaint_draft_en: str = ""
    complaint_draft_ne: str = ""
    confidence: Literal["low", "medium", "high"]
    caveats: list[str] = Field(default_factory=list)


def _resolve_image_input(
    image: bytes | str | Path | BinaryIO | None,
    mime_type: str | None,
) -> tuple[bytes | None, str | None]:
    """Validate and resolve optional image input into (bytes, mime_type)."""
    if image is None:
        return None, None

    resolved_mime = mime_type
    if isinstance(image, (bytes, bytearray)):
        data = bytes(image)
    elif isinstance(image, (str, Path)):
        path = Path(image)
        if not path.exists():
            raise ValueError(f"Image file not found: {path}")
        data = path.read_bytes()
        if not resolved_mime:
            guessed, _ = mimetypes.guess_type(str(path))
            resolved_mime = guessed
    elif hasattr(image, "read"):
        raw = image.read()
        if not isinstance(raw, (bytes, bytearray)):
            raise ValueError("Image stream must return bytes.")
        data = bytes(raw)
    else:
        raise ValueError("Unsupported image input type.")

    if not data:
        raise ValueError("Image data must not be empty.")

    resolved_mime = (resolved_mime or "image/jpeg").lower().strip()
    if resolved_mime not in SUPPORTED_IMAGE_MIME_TYPES:
        raise ValueError(
            f"Unsupported image format '{resolved_mime}'. "
            f"Supported formats: {', '.join(sorted(SUPPORTED_IMAGE_MIME_TYPES))}."
        )
    return data, resolved_mime


def _classify_issue_detailed_sync(
    description: str,
    image: bytes | str | Path | BinaryIO | None = None,
    mime_type: str | None = None,
    *,
    client: genai.Client | None = None,
    model: str | None = None,
) -> dict:
    """Synchronous implementation for classifyIssue."""
    if not description or not description.strip():
        raise ValueError("description must not be empty.")

    truncated = False
    processed_desc = description.strip()
    if len(processed_desc) > MAX_ISSUE_DESCRIPTION_CHARS:
        processed_desc = processed_desc[:MAX_ISSUE_DESCRIPTION_CHARS]
        truncated = True

    image_bytes, resolved_mime = _resolve_image_input(image, mime_type)

    prompt = build_issue_classification_prompt(description=processed_desc)
    contents: Any
    if image_bytes is not None and resolved_mime is not None:
        image_part = genai_types.Part.from_bytes(
            data=image_bytes,
            mime_type=resolved_mime,
        )
        contents = [prompt, image_part]
    else:
        contents = prompt

    result = generate_structured_content(
        contents=contents,
        schema=IssueClassificationDetailedResult,
        system_instruction=ISSUE_CLASSIFICATION_DETAILED_SYSTEM_INSTRUCTION,
        client=client,
        model=model,
    )
    output = result.model_dump()
    if truncated:
        output["caveats"].append(
            f"Description exceeded {MAX_ISSUE_DESCRIPTION_CHARS} characters and was truncated."
        )
    return output


async def classifyIssue(
    description: str,
    image: bytes | str | Path | BinaryIO | None = None,
    mime_type: str | None = None,
    *,
    client: genai.Client | None = None,
    model: str | None = None,
) -> dict:
    """Classify a citizen's issue description and optional image using Gemini."""
    return await asyncio.to_thread(
        _classify_issue_detailed_sync,
        description,
        image,
        mime_type,
        client=client,
        model=model,
    )
