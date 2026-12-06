"""Citizen issue analysis and reporting endpoints."""

import inspect
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import ValidationError
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.core.config import Settings, get_settings
from app.core.security import (
    detect_image_mime_type,
    read_upload_bounded,
    require_demo_admin,
    validate_image_upload,
)
from app.repositories.database import WardWiseRepository, get_repository
from app.schemas.issue import (
    IssueAnalysisResponse,
    IssueCategory,
    IssueCreateRequest,
    IssueCreateResponse,
    IssueModerationListResponse,
    IssueModerationRequest,
    IssueModerationResponse,
    IssueReportRecord,
)
from app.services.ai_client import (
    AIServiceBadRequestError,
    AIServiceExecutionError,
    AIServiceRateLimitError,
    AIServiceUnavailableError,
    GeminiServiceBridge,
    get_ai_bridge,
    raise_ai_http_exception,
)

router = APIRouter(prefix="/issues", tags=["issues"])


def _parse_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes", "on"}
    return False


def _accepts_mime_type(fn: object) -> bool:
    try:
        sig = inspect.signature(fn)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False
    return "mime_type" in sig.parameters or any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
    )


@router.post(
    "/analyze",
    response_model=IssueAnalysisResponse,
    summary="Analyze citizen issue description and optional photo without creating a report",
)
async def analyze_issue_endpoint(
    description: str = Form(..., min_length=5, max_length=2000),
    location: Optional[str] = Form(default=None, max_length=300),
    image: Optional[UploadFile] = File(default=None),
    settings: Settings = Depends(get_settings),
    repo: WardWiseRepository = Depends(get_repository),
    ai: GeminiServiceBridge = Depends(get_ai_bridge),
) -> IssueAnalysisResponse:
    """Validate optional photo, store it in restricted storage, and call classifyIssue()."""
    cleaned_description = description.strip()
    if len(cleaned_description) < 5:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Issue description must be at least 5 characters long.",
        )

    image_bytes: Optional[bytes] = None
    image_mime_type: Optional[str] = None
    image_ref: Optional[str] = None

    if image is not None and image.filename:
        image_bytes = await read_upload_bounded(image, settings.max_image_bytes, label="Image")
        safe_name = validate_image_upload(
            filename=image.filename,
            content_type=image.content_type,
            data=image_bytes,
            max_bytes=settings.max_image_bytes,
        )
        image_mime_type = detect_image_mime_type(
            image_bytes,
            filename=safe_name,
            content_type=image.content_type,
        )
        image_ref = repo.save_issue_image(safe_name, image_bytes)

    classifier_input = cleaned_description
    if location and location.strip():
        classifier_input = f"{cleaned_description}\nUser-provided location: {location.strip()}"

    try:
        if image_mime_type is not None and _accepts_mime_type(ai.classify_issue):
            analysis = await ai.classify_issue(
                classifier_input,
                image_bytes,
                mime_type=image_mime_type,
            )
        else:
            analysis = await ai.classify_issue(classifier_input, image_bytes)
    except (
        AIServiceUnavailableError,
        AIServiceRateLimitError,
        AIServiceBadRequestError,
        AIServiceExecutionError,
    ) as exc:
        raise_ai_http_exception(exc)

    analysis.imageRef = image_ref
    return analysis


@router.post(
    "",
    response_model=IssueCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Save a citizen-confirmed issue report with status awaiting_review",
)
async def create_issue_endpoint(
    request: Request,
    settings: Settings = Depends(get_settings),
    repo: WardWiseRepository = Depends(get_repository),
) -> IssueCreateResponse:
    """
    Persist citizen-confirmed report details and create a linked feed post.

    Supports both Member 1's multipart/form-data contract:
      description, location, category, confirmedByCitizen, ward?, aiSummary?, image?
    and application/json IssueCreateRequest payloads.
    """
    content_type = request.headers.get("content-type", "").lower()

    if "multipart/form-data" in content_type:
        form = await request.form()
        description = str(form.get("description") or "").strip()
        location = str(form.get("location") or "").strip() or None
        raw_category = str(form.get("category") or "").strip()
        confirmed_raw = form.get("confirmedByCitizen")
        if confirmed_raw is None:
            confirmed_raw = form.get("citizenConfirmed")
        confirmed = _parse_bool(confirmed_raw)
        ward = str(form.get("ward") or "").strip() or None
        ai_summary = str(form.get("aiSummary") or form.get("summary") or "").strip() or None
        image_ref = str(form.get("imageRef") or "").strip() or None

        uploaded = form.get("image")
        if isinstance(uploaded, (UploadFile, StarletteUploadFile)) and uploaded.filename:
            image_bytes = await read_upload_bounded(uploaded, settings.max_image_bytes, label="Image")
            safe_name = validate_image_upload(
                filename=uploaded.filename,
                content_type=uploaded.content_type,
                data=image_bytes,
                max_bytes=settings.max_image_bytes,
            )
            image_ref = repo.save_issue_image(safe_name, image_bytes)

        try:
            category = IssueCategory(raw_category)
        except ValueError as exc:
            allowed = ", ".join(c.value for c in IssueCategory)
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Invalid category '{raw_category}'. Allowed values: {allowed}.",
            ) from exc

        try:
            payload = IssueCreateRequest(
                description=description,
                category=category,
                summary=ai_summary,
                ward=ward,
                locationText=location,
                imageRef=image_ref,
                citizenConfirmed=confirmed,
            )
        except ValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=exc.errors(),
            ) from exc
    else:
        try:
            body = await request.json()
            payload = IssueCreateRequest.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=exc.errors(),
            ) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid JSON request body.",
            ) from exc

    if not payload.citizenConfirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Issue report must be explicitly confirmed by the citizen before saving.",
        )

    report, feed_post_id, feed_item = repo.create_issue_report(payload)
    return IssueCreateResponse(item=feed_item, report=report, feedPostId=feed_post_id)


@router.get(
    "/pending",
    response_model=list[IssueReportRecord],
    summary="List citizen issue reports awaiting moderator review (demo-admin)",
)
def list_pending_issues_endpoint(
    _admin_context: dict = Depends(require_demo_admin),
    repo: WardWiseRepository = Depends(get_repository),
) -> list[IssueReportRecord]:
    """Return all citizen issue reports with status awaiting_review."""
    return repo.list_pending_issues()


@router.get(
    "/moderation",
    response_model=IssueModerationListResponse,
    summary="List moderation queue, history, and counts (demo-admin)",
)
def list_moderation_issues_endpoint(
    status_filter: Optional[str] = Query(
        default="all",
        alias="status",
        pattern="^(all|awaiting_review|approved|rejected)$",
    ),
    _admin_context: dict = Depends(require_demo_admin),
    repo: WardWiseRepository = Depends(get_repository),
) -> IssueModerationListResponse:
    """Return moderation items and aggregate status counts for administrators."""
    items, stats = repo.list_moderation_issues(status_filter=status_filter)
    return IssueModerationListResponse(items=items, stats=stats)


@router.post(
    "/{issue_id}/moderate",
    response_model=IssueModerationResponse,
    summary="Approve or reject a citizen issue report (demo-admin)",
)
def moderate_issue_endpoint(
    issue_id: str,
    payload: IssueModerationRequest,
    _admin_context: dict = Depends(require_demo_admin),
    repo: WardWiseRepository = Depends(get_repository),
) -> IssueModerationResponse:
    """Approve (publish to feed) or reject a citizen issue report."""
    result = repo.moderate_issue_report(
        issue_id=issue_id,
        action=payload.action,
        reason=payload.reason,
    )
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Issue report '{issue_id}' not found.",
        )
    report, feed_post_id, feed_item = result
    return IssueModerationResponse(report=report, item=feed_item, feedPostId=feed_post_id)


_ISSUE_EXT_TO_MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


@router.get(
    "/{issue_id}/image",
    summary="Retrieve a citizen issue image (public for approved reports, admin-only otherwise)",
)
def get_issue_image_endpoint(
    issue_id: str,
    x_demo_admin_token: Optional[str] = Header(default=None, alias="X-Demo-Admin-Token"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    settings: Settings = Depends(get_settings),
    repo: WardWiseRepository = Depends(get_repository),
) -> FileResponse:
    """Serve an uploaded citizen issue image, restricting unapproved images to admins."""
    image_info = repo.get_issue_image_info(issue_id)
    if image_info is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Issue image not found.",
        )
    image_path, report_status = image_info
    if report_status != "approved":
        require_demo_admin(
            x_demo_admin_token=x_demo_admin_token,
            authorization=authorization,
            settings=settings,
        )
    media_type = _ISSUE_EXT_TO_MIME.get(image_path.suffix.lower(), "application/octet-stream")
    return FileResponse(
        path=str(image_path),
        media_type=media_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=300",
        },
    )
