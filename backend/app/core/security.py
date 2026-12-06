"""Security, demo-admin authorization, and upload validation helpers."""

import hmac
import re
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from fastapi import Depends, Header, HTTPException, UploadFile, status

from app.core.config import Settings, get_settings

ALLOWED_PDF_CONTENT_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/octet-stream",
}

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_IMAGE_CONTENT_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
}

ALLOWED_NOTICE_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_NOTICE_CONTENT_TYPES = ALLOWED_PDF_CONTENT_TYPES | ALLOWED_IMAGE_CONTENT_TYPES

_EXT_TO_MIME = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: Optional[str], default_name: str = "upload") -> str:
    """Return a safe single-segment filename with no path traversal."""
    if not filename:
        return default_name
    base = Path(filename).name
    cleaned = _SAFE_FILENAME_RE.sub("_", base).strip("._")
    return cleaned or default_name


def validate_optional_source_url(source_url: Optional[str]) -> Optional[str]:
    """Validate an optional HTTP(S) source URL as metadata without fetching it."""
    if source_url is None:
        return None
    trimmed = source_url.strip()
    if not trimmed:
        return None
    parsed = urlparse(trimmed)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="sourceUrl must be a valid http:// or https:// URL.",
        )
    return trimmed


def validate_pdf_upload(
    filename: Optional[str],
    content_type: Optional[str],
    data: bytes,
    max_bytes: int,
) -> str:
    """Validate uploaded PDF extension, MIME type, size, and magic header."""
    safe_name = sanitize_filename(filename, default_name="notice.pdf")
    if not safe_name.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files (.pdf) are supported for notice uploads.",
        )

    if content_type and content_type.lower() not in ALLOWED_PDF_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported content type '{content_type}'. Expected application/pdf.",
        )

    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded PDF file is empty.",
        )

    if len(data) > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"PDF exceeds the maximum allowed size of {max_mb} MB.",
        )

    if not data.lstrip()[:5].startswith(b"%PDF-"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid PDF file signature. Please upload a valid PDF document.",
        )

    return safe_name


def _detect_image_mime_from_bytes(data: bytes) -> Optional[str]:
    """Detect canonical image MIME type from magic bytes."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _has_valid_image_signature(data: bytes) -> bool:
    """Check JPEG, PNG, or WebP magic bytes."""
    return _detect_image_mime_from_bytes(data) is not None


def detect_image_mime_type(
    data: bytes,
    filename: Optional[str] = None,
    content_type: Optional[str] = None,
) -> str:
    """Return canonical image MIME type from bytes, falling back to extension/header."""
    detected = _detect_image_mime_from_bytes(data)
    if detected:
        return detected
    if filename:
        ext = Path(filename).suffix.lower()
        if ext in _EXT_TO_MIME and _EXT_TO_MIME[ext].startswith("image/"):
            return _EXT_TO_MIME[ext]
    if content_type:
        cleaned = content_type.split(";")[0].strip().lower()
        if cleaned == "image/jpg":
            return "image/jpeg"
        if cleaned in ALLOWED_IMAGE_CONTENT_TYPES:
            return cleaned
    return "image/jpeg"


def validate_notice_upload(
    filename: Optional[str],
    content_type: Optional[str],
    data: bytes,
    max_bytes: int,
) -> tuple[str, str]:
    """Validate uploaded PDF or image notice file and return (safe_name, canonical_mime_type)."""
    safe_name = sanitize_filename(filename, default_name="notice.pdf")
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_NOTICE_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported notice file format. Allowed formats: PDF, JPG, JPEG, PNG, WEBP.",
        )

    cleaned_ct = content_type.split(";")[0].strip().lower() if content_type else None
    if cleaned_ct and cleaned_ct not in ALLOWED_NOTICE_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported content type '{content_type}'. Allowed: PDF, JPEG, PNG, WEBP.",
        )

    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded notice file is empty.",
        )

    if len(data) > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Uploaded file exceeds the maximum allowed size of {max_mb} MB.",
        )

    if ext == ".pdf":
        if not data.lstrip()[:5].startswith(b"%PDF-"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid PDF file signature. Please upload a valid PDF document.",
            )
        return safe_name, "application/pdf"

    detected_mime = _detect_image_mime_from_bytes(data)
    if not detected_mime:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image file content. Please upload a valid JPG, PNG, or WEBP image.",
        )
    return safe_name, detected_mime


def validate_image_upload(
    filename: Optional[str],
    content_type: Optional[str],
    data: bytes,
    max_bytes: int,
) -> str:
    """Validate optional citizen issue image upload."""
    safe_name = sanitize_filename(filename, default_name="issue.jpg")
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image format. Allowed formats: JPG, JPEG, PNG, WEBP.",
        )

    if content_type and content_type.lower() not in ALLOWED_IMAGE_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported image content type '{content_type}'.",
        )

    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded image file is empty.",
        )

    if len(data) > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Image exceeds the maximum allowed size of {max_mb} MB.",
        )

    if not _has_valid_image_signature(data):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image file content. Please upload a valid JPG, PNG, or WEBP image.",
        )

    return safe_name


async def read_upload_bounded(
    upload: UploadFile,
    max_bytes: int,
    label: str = "Uploaded file",
) -> bytes:
    """Read an UploadFile in chunks up to max_bytes + 1 to prevent unbounded memory buffering."""
    chunks: list[bytes] = []
    total = 0
    chunk_size = 1024 * 1024  # 1 MB
    while True:
        chunk = await upload.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            max_mb = max(1, max_bytes // (1024 * 1024))
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"{label} exceeds the maximum allowed size of {max_mb} MB.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _extract_admin_token(
    x_demo_admin_token: Optional[str],
    authorization: Optional[str],
) -> Optional[str]:
    """Extract admin token from X-Demo-Admin-Token or Authorization: Bearer header."""
    if x_demo_admin_token and x_demo_admin_token.strip():
        return x_demo_admin_token.strip()
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        return token or None
    return None


def require_demo_admin(
    x_demo_admin_token: Optional[str] = Header(default=None, alias="X-Demo-Admin-Token"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    settings: Settings = Depends(get_settings),
) -> dict:
    """
    Demo-only admin authorization guard.

    Requires X-Demo-Admin-Token or Authorization: Bearer <token> matching DEMO_ADMIN_TOKEN
    using constant-time comparison. Fails closed in production if unconfigured or default.

    NOTE: This is a prototype demo-admin check and NOT a verified government account.
    """
    expected = settings.DEMO_ADMIN_TOKEN
    is_production = settings.APP_ENV.strip().lower() == "production"
    provided = _extract_admin_token(x_demo_admin_token, authorization)

    if is_production:
        if not expected or expected == "wardwise-demo-admin-token":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Admin authentication is not securely configured for production.",
            )
    elif not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Demo admin authorization is not configured on the server.",
        )

    if not provided:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator token required.",
        )

    if not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid administrator credentials.",
        )

    return {
        "role": "demo_admin",
        "isVerifiedGovernment": False,
        "label": "Demo Admin (unverified prototype account)",
    }
