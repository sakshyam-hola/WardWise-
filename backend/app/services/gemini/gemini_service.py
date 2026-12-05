"""Reusable Gemini client configuration, structured generation, and error handling."""

from __future__ import annotations

import json
import os
import re
from typing import Any, TypeVar

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"


class GeminiServiceError(Exception):
    """Base exception for Gemini service failures."""


class GeminiConfigurationError(GeminiServiceError):
    """Raised when required Gemini configuration (e.g. API key) is missing."""


class GeminiRateLimitError(GeminiServiceError):
    """Raised when the Gemini API returns a rate-limit / quota error."""


class GeminiResponseError(GeminiServiceError):
    """Raised when the Gemini API returns an empty, malformed, or invalid response."""


def get_gemini_api_key() -> str:
    """Read the Gemini API key from the environment."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise GeminiConfigurationError(
            "GEMINI_API_KEY environment variable is not set."
        )
    return api_key


def get_gemini_model() -> str:
    """Read the Gemini model ID from the environment, falling back to default."""
    model = os.getenv("GEMINI_MODEL", "").strip()
    return model or DEFAULT_GEMINI_MODEL


def create_gemini_client(api_key: str | None = None) -> genai.Client:
    """Create a reusable Google Gen AI client."""
    resolved_key = api_key if api_key is not None else get_gemini_api_key()
    if not resolved_key or not resolved_key.strip():
        raise GeminiConfigurationError(
            "GEMINI_API_KEY environment variable is not set."
        )
    return genai.Client(api_key=resolved_key.strip())


def _strip_markdown_fences(raw_text: str) -> str:
    """Strip optional ```json ... ``` markdown fences from model output."""
    text = raw_text.strip()
    fence_match = re.match(r"^```(?:json)?\s*\n?(.*?)\n?```$", text, re.DOTALL | re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()
    return text


def parse_and_validate_json(raw_text: str, schema: type[T]) -> T:
    """Parse raw JSON text and validate it against a Pydantic model."""
    if not raw_text or not raw_text.strip():
        raise GeminiResponseError("Gemini returned an empty response.")

    cleaned = _strip_markdown_fences(raw_text)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise GeminiResponseError(f"Malformed JSON from Gemini: {exc}") from exc

    try:
        return schema.model_validate(data)
    except ValidationError as exc:
        raise GeminiResponseError(f"Response failed schema validation: {exc}") from exc


def generate_structured_content(
    contents: Any,
    schema: type[T],
    system_instruction: str,
    *,
    client: genai.Client | None = None,
    model: str | None = None,
    temperature: float = 0.1,
) -> T:
    """Call Gemini with structured JSON output and validate against a Pydantic schema."""
    active_client = client or create_gemini_client()
    active_model = model or get_gemini_model()

    config = genai_types.GenerateContentConfig(
        system_instruction=system_instruction,
        response_mime_type="application/json",
        response_schema=schema,
        temperature=temperature,
    )

    try:
        response = active_client.models.generate_content(
            model=active_model,
            contents=contents,
            config=config,
        )
    except genai_errors.APIError as exc:
        status_code = getattr(exc, "code", None)
        if status_code == 429 or "429" in str(exc) or "quota" in str(exc).lower():
            raise GeminiRateLimitError(f"Gemini API rate limit exceeded: {exc}") from exc
        raise GeminiServiceError(f"Gemini API error: {exc}") from exc
    except Exception as exc:
        raise GeminiServiceError(f"Unexpected error calling Gemini API: {exc}") from exc

    raw_text = getattr(response, "text", None) or ""
    return parse_and_validate_json(raw_text, schema)
