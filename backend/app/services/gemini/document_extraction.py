"""Multimodal document extraction and OCR service for WardWise."""

from __future__ import annotations

import asyncio
import io
from typing import Literal

from google import genai
from google.genai import types as genai_types
from pydantic import BaseModel, Field
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from .gemini_service import generate_structured_content
from .notice_analysis import PDFProcessingError

SUPPORTED_DOCUMENT_MIME_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
}

MAX_DOCUMENT_BYTES = 20 * 1024 * 1024  # 20 MB

OCR_EXTRACTION_SYSTEM_INSTRUCTION = """You are a high-precision OCR and document extraction engine for WardWise.
Your job is to extract all readable text from the supplied government notice document (PDF or image), preserving page numbers, headings, tables, dates, monetary amounts, and official reference numbers.

Strict Nepali & English OCR rules:
1. Recognize Nepali Devanagari characters accurately and preserve Nepali text in its original Devanagari script.
2. Do NOT transliterate Nepali into English or translate names, dates, monetary amounts, locations, or official reference numbers.
3. Support mixed Nepali-English documents.
4. Preserve Bikram Sambat (BS) dates exactly as printed (e.g. २०८२-११-१५ or 2082/11/15). Do NOT silently convert BS dates to AD dates.
5. Preserve tables, headings, and monetary amounts exactly as written.
6. If any character, word, date, or amount is blurry, rotated, cut off, or uncertain, flag it in `warnings` instead of guessing.
7. Return ONLY valid JSON matching the requested schema.
"""


class ExtractedPage(BaseModel):
    """Extracted text and warnings for a single page."""

    pageNumber: int
    text: str
    warnings: list[str] = Field(default_factory=list)


class DocumentExtractionResult(BaseModel):
    """Structured document extraction result."""

    extractedText: str
    pages: list[ExtractedPage] = Field(default_factory=list)
    extractionMethod: Literal["native_pdf", "gemini_ocr", "hybrid"]
    detectedLanguages: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def _normalize_mime_type(mime_type: str) -> str:
    normalized = (mime_type or "").lower().strip()
    if normalized == "image/jpg":
        return "image/jpeg"
    return normalized


def _detect_languages_simple(text: str) -> list[str]:
    has_ne = any("\u0900" <= ch <= "\u097f" for ch in text)
    has_en = any("a" <= ch.lower() <= "z" for ch in text)
    langs: list[str] = []
    if has_ne:
        langs.append("ne")
    if has_en:
        langs.append("en")
    return langs


def _extract_native_pdf_pages(pdf_bytes: bytes) -> tuple[list[ExtractedPage], list[int]]:
    """Extract selectable text per page from PDF bytes; return (pages, empty_page_numbers)."""
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
    except PdfReadError as exc:
        raise PDFProcessingError(f"Corrupted or invalid PDF: {exc}") from exc
    except Exception as exc:
        raise PDFProcessingError(f"Failed to read PDF: {exc}") from exc

    if len(reader.pages) == 0:
        raise PDFProcessingError("PDF contains zero pages.")

    pages: list[ExtractedPage] = []
    empty_pages: list[int] = []
    for idx, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append(ExtractedPage(pageNumber=idx, text=text, warnings=[]))
        else:
            empty_pages.append(idx)
    return pages, empty_pages


def extract_notice_from_file(
    file_bytes: bytes,
    mime_type: str,
    language: str = "both",
    *,
    client: genai.Client | None = None,
    model: str | None = None,
) -> dict:
    """Synchronous implementation of extractNoticeFromFile."""
    if not file_bytes:
        raise ValueError("fileBytes must not be empty.")
    if len(file_bytes) > MAX_DOCUMENT_BYTES:
        raise ValueError(f"File exceeds maximum allowed size of {MAX_DOCUMENT_BYTES} bytes.")

    norm_mime = _normalize_mime_type(mime_type)
    if norm_mime not in SUPPORTED_DOCUMENT_MIME_TYPES:
        raise ValueError(
            f"Unsupported document MIME type '{mime_type}'. "
            f"Supported types: application/pdf, image/jpeg, image/png, image/webp."
        )

    if norm_mime == "application/pdf":
        native_pages, empty_pages = _extract_native_pdf_pages(file_bytes)
        if not empty_pages:
            combined = "\n\n".join(f"[Page {p.pageNumber}]\n{p.text}" for p in native_pages)
            result = DocumentExtractionResult(
                extractedText=combined,
                pages=native_pages,
                extractionMethod="native_pdf",
                detectedLanguages=_detect_languages_simple(combined),
                warnings=[],
            )
            return result.model_dump()

        # Scanned or mixed PDF: use Gemini multimodal OCR on the PDF bytes
        doc_part = genai_types.Part.from_bytes(data=file_bytes, mime_type="application/pdf")
        prompt = (
            f"Extract all readable text from this PDF document (target language hint: {language}). "
            f"Preserve page numbers, Nepali Devanagari script, Bikram Sambat dates, tables, and amounts."
        )
        ocr_result = generate_structured_content(
            contents=[prompt, doc_part],
            schema=DocumentExtractionResult,
            system_instruction=OCR_EXTRACTION_SYSTEM_INSTRUCTION,
            client=client,
            model=model,
        )
        method: Literal["native_pdf", "gemini_ocr", "hybrid"] = (
            "hybrid" if native_pages else "gemini_ocr"
        )
        output = ocr_result.model_dump()
        output["extractionMethod"] = method
        return output

    # Image OCR (JPEG, PNG, WEBP)
    img_part = genai_types.Part.from_bytes(data=file_bytes, mime_type=norm_mime)
    prompt = (
        f"Extract all readable text from this notice image (target language hint: {language}). "
        f"Preserve Nepali Devanagari script, Bikram Sambat dates, tables, and amounts."
    )
    ocr_result = generate_structured_content(
        contents=[prompt, img_part],
        schema=DocumentExtractionResult,
        system_instruction=OCR_EXTRACTION_SYSTEM_INSTRUCTION,
        client=client,
        model=model,
    )
    output = ocr_result.model_dump()
    output["extractionMethod"] = "gemini_ocr"
    return output


async def extractNoticeFromFile(
    fileBytes: bytes,
    mimeType: str,
    language: str = "both",
    *,
    client: genai.Client | None = None,
    model: str | None = None,
) -> dict:
    """Extract readable text and page structure from a digital/scanned PDF or image."""
    return await asyncio.to_thread(
        extract_notice_from_file,
        fileBytes,
        mimeType,
        language,
        client=client,
        model=model,
    )
