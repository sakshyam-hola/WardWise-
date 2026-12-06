"""SQLite-backed persistence and restricted local file storage for WardWise MVP."""

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.config import Settings, get_settings
from app.schemas.feed import FeedPost, FeedPostType
from app.schemas.issue import (
    IssueCategory,
    IssueCreateRequest,
    IssueModerationStats,
    IssueReportRecord,
)
from app.schemas.notice import NoticePublishRequest, NoticeRecord, SourcePage


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


class WardWiseRepository:
    """Repository handling persistent records and restricted upload storage."""

    def __init__(self, database_path: str, upload_dir: str) -> None:
        self.database_path = database_path
        self.upload_dir = Path(upload_dir)
        self.pdf_dir = self.upload_dir / "notices"
        self.issue_image_dir = self.upload_dir / "issues"
        self.pdf_dir.mkdir(parents=True, exist_ok=True)
        self.issue_image_dir.mkdir(parents=True, exist_ok=True)

        if database_path != ":memory:":
            Path(database_path).parent.mkdir(parents=True, exist_ok=True)

        self._lock = threading.RLock()
        self.conn = sqlite3.connect(database_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self._lock:
            self.conn.execute("PRAGMA busy_timeout = 5000;")
            if database_path != ":memory:":
                self.conn.execute("PRAGMA journal_mode = WAL;")
        self._init_schema()

    def _init_schema(self) -> None:
        with self.conn:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    file_name TEXT NOT NULL,
                    mime_type TEXT NOT NULL DEFAULT 'application/pdf',
                    storage_path TEXT NOT NULL,
                    source_url TEXT,
                    page_count INTEGER NOT NULL,
                    pages_json TEXT NOT NULL,
                    full_text TEXT NOT NULL,
                    extraction_method TEXT NOT NULL DEFAULT 'pypdf',
                    detected_languages_json TEXT NOT NULL DEFAULT '[]',
                    extraction_warnings_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS notices (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    file_name TEXT NOT NULL,
                    page_count INTEGER NOT NULL,
                    source_url TEXT,
                    notice_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    issuing_authority TEXT,
                    published_date TEXT,
                    deadline TEXT,
                    project_name TEXT,
                    location TEXT,
                    budget_text TEXT,
                    tender_reference TEXT,
                    summary_en TEXT NOT NULL,
                    summary_ne TEXT NOT NULL,
                    key_points_json TEXT NOT NULL,
                    missing_fields_json TEXT NOT NULL,
                    uncertainties_json TEXT NOT NULL,
                    source_pages_json TEXT NOT NULL,
                    review_notes TEXT,
                    published_by_role TEXT NOT NULL,
                    is_verified_government INTEGER NOT NULL,
                    is_ai_summary INTEGER NOT NULL,
                    published_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS issue_reports (
                    id TEXT PRIMARY KEY,
                    category TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    description TEXT NOT NULL,
                    ward TEXT,
                    landmark TEXT,
                    location_text TEXT,
                    image_ref TEXT,
                    image_storage_path TEXT,
                    status TEXT NOT NULL,
                    rejection_reason TEXT,
                    moderated_at TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS feed_posts (
                    id TEXT PRIMARY KEY,
                    post_type TEXT NOT NULL,
                    reference_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    summary_ne TEXT,
                    category TEXT,
                    issuing_authority TEXT,
                    source_url TEXT,
                    location TEXT,
                    status TEXT NOT NULL,
                    is_ai_summary INTEGER NOT NULL,
                    is_verified_government INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    metadata_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS questions (
                    id TEXT PRIMARY KEY,
                    notice_id TEXT NOT NULL,
                    question TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    cannot_answer INTEGER NOT NULL,
                    evidence_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            self._ensure_document_columns()
            self._ensure_issue_columns()

    def _ensure_document_columns(self) -> None:
        """Migrate existing documents table to include extraction metadata columns."""
        existing = {
            row["name"]
            for row in self.conn.execute("PRAGMA table_info(documents)").fetchall()
        }
        migrations = {
            "mime_type": "TEXT NOT NULL DEFAULT 'application/pdf'",
            "extraction_method": "TEXT NOT NULL DEFAULT 'pypdf'",
            "detected_languages_json": "TEXT NOT NULL DEFAULT '[]'",
            "extraction_warnings_json": "TEXT NOT NULL DEFAULT '[]'",
        }
        for col, col_def in migrations.items():
            if col not in existing:
                self.conn.execute(f"ALTER TABLE documents ADD COLUMN {col} {col_def}")

    def _ensure_issue_columns(self) -> None:
        """Migrate existing issue_reports table to include moderation metadata columns."""
        existing = {
            row["name"]
            for row in self.conn.execute("PRAGMA table_info(issue_reports)").fetchall()
        }
        migrations = {
            "rejection_reason": "TEXT",
            "moderated_at": "TEXT",
        }
        for col, col_def in migrations.items():
            if col not in existing:
                self.conn.execute(f"ALTER TABLE issue_reports ADD COLUMN {col} {col_def}")

    def save_notice_document(
        self,
        file_name: str,
        file_bytes: bytes,
        page_count: int,
        pages: List[SourcePage],
        full_text: str,
        source_url: Optional[str] = None,
        mime_type: str = "application/pdf",
        extraction_method: str = "pypdf",
        detected_languages: Optional[List[str]] = None,
        extraction_warnings: Optional[List[str]] = None,
    ) -> str:
        """Persist uploaded notice bytes, extracted page text, and extraction metadata."""
        doc_id = f"doc_{uuid.uuid4().hex[:12]}"
        storage_path = (self.pdf_dir / f"{doc_id}_{file_name}").resolve()
        if not storage_path.is_relative_to(self.pdf_dir.resolve()):
            raise ValueError("Invalid notice storage path.")
        storage_path.write_bytes(file_bytes)

        pages_json = json.dumps([p.model_dump() for p in pages], ensure_ascii=False)
        languages_json = json.dumps(detected_languages or [], ensure_ascii=False)
        warnings_json = json.dumps(extraction_warnings or [], ensure_ascii=False)
        created_at = utc_now_iso()

        with self._lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO documents (
                    id, file_name, mime_type, storage_path, source_url, page_count,
                    pages_json, full_text, extraction_method,
                    detected_languages_json, extraction_warnings_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    file_name,
                    mime_type,
                    str(storage_path),
                    source_url,
                    page_count,
                    pages_json,
                    full_text,
                    extraction_method,
                    languages_json,
                    warnings_json,
                    created_at,
                ),
            )
        return doc_id

    def save_pdf_document(
        self,
        file_name: str,
        pdf_bytes: bytes,
        page_count: int,
        pages: List[SourcePage],
        full_text: str,
        source_url: Optional[str] = None,
    ) -> str:
        """Backward-compatible wrapper to persist uploaded PDF documents."""
        return self.save_notice_document(
            file_name=file_name,
            file_bytes=pdf_bytes,
            page_count=page_count,
            pages=pages,
            full_text=full_text,
            source_url=source_url,
            mime_type="application/pdf",
            extraction_method="pypdf",
            detected_languages=[],
            extraction_warnings=[],
        )

    def get_document(self, document_id: str) -> Optional[Dict[str, Any]]:
        """Fetch stored document metadata and extracted text by ID."""
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM documents WHERE id = ?", (document_id,)
            ).fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "fileName": row["file_name"],
            "mimeType": row["mime_type"],
            "storagePath": row["storage_path"],
            "sourceUrl": row["source_url"],
            "pageCount": row["page_count"],
            "pages": json.loads(row["pages_json"]),
            "fullText": row["full_text"],
            "extractionMethod": row["extraction_method"],
            "detectedLanguages": json.loads(row["detected_languages_json"]),
            "extractionWarnings": json.loads(row["extraction_warnings_json"]),
            "createdAt": row["created_at"],
        }

    def save_issue_image(self, file_name: str, image_bytes: bytes) -> str:
        """Store a citizen issue photo in restricted local storage and return an opaque imageRef."""
        ext = Path(file_name).suffix.lower() or ".jpg"
        image_ref = f"img_{uuid.uuid4().hex[:12]}{ext}"
        storage_path = self.issue_image_dir / image_ref
        storage_path.write_bytes(image_bytes)
        return image_ref

    def resolve_issue_image_path(self, image_ref: Optional[str]) -> Optional[str]:
        """Verify an opaque imageRef exists in restricted storage and return its internal path."""
        if not image_ref:
            return None
        safe_ref = Path(image_ref).name
        candidate = self.issue_image_dir / safe_ref
        if candidate.is_file():
            return str(candidate)
        return None

    def publish_notice(
        self,
        payload: NoticePublishRequest,
        document: Dict[str, Any],
        admin_context: Dict[str, Any],
    ) -> tuple[NoticeRecord, str]:
        """Persist a reviewed notice and create its linked feed_posts record."""
        notice_id = f"notice_{uuid.uuid4().hex[:12]}"
        feed_post_id = f"post_{uuid.uuid4().hex[:12]}"
        published_at = utc_now_iso()
        source_url = payload.sourceUrl or document.get("sourceUrl")
        published_by_role = admin_context.get("role", "demo_admin")
        is_verified = bool(admin_context.get("isVerifiedGovernment", False))

        notice = NoticeRecord(
            id=notice_id,
            documentId=payload.documentId,
            fileName=document["fileName"],
            pageCount=document["pageCount"],
            sourceUrl=source_url,
            noticeType=payload.noticeType,
            title=payload.title,
            issuingAuthority=payload.issuingAuthority,
            publishedDate=payload.publishedDate,
            deadline=payload.deadline,
            projectName=payload.projectName,
            location=payload.location,
            budgetText=payload.budgetText,
            tenderReference=payload.tenderReference,
            summaryEn=payload.summaryEn,
            summaryNe=payload.summaryNe,
            keyPoints=payload.keyPoints,
            missingFields=payload.missingFields,
            uncertainties=payload.uncertainties,
            sourcePages=payload.sourcePages,
            reviewNotes=payload.reviewNotes,
            publishedByRole=published_by_role,
            isVerifiedGovernment=is_verified,
            isAiSummary=True,
            publishedAt=published_at,
        )

        metadata = {
            "noticeType": notice.noticeType,
            "publishedDate": notice.publishedDate,
            "deadline": notice.deadline,
            "projectName": notice.projectName,
            "budgetText": notice.budgetText,
            "tenderReference": notice.tenderReference,
            "keyPoints": notice.keyPoints,
            "sourcePages": notice.sourcePages,
            "fileName": notice.fileName,
            "pageCount": notice.pageCount,
            "publishedByRole": notice.publishedByRole,
        }

        with self._lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO notices (
                    id, document_id, file_name, page_count, source_url, notice_type,
                    title, issuing_authority, published_date, deadline, project_name,
                    location, budget_text, tender_reference, summary_en, summary_ne,
                    key_points_json, missing_fields_json, uncertainties_json,
                    source_pages_json, review_notes, published_by_role,
                    is_verified_government, is_ai_summary, published_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    notice.id,
                    notice.documentId,
                    notice.fileName,
                    notice.pageCount,
                    notice.sourceUrl,
                    notice.noticeType,
                    notice.title,
                    notice.issuingAuthority,
                    notice.publishedDate,
                    notice.deadline,
                    notice.projectName,
                    notice.location,
                    notice.budgetText,
                    notice.tenderReference,
                    notice.summaryEn,
                    notice.summaryNe,
                    json.dumps(notice.keyPoints, ensure_ascii=False),
                    json.dumps(notice.missingFields, ensure_ascii=False),
                    json.dumps(notice.uncertainties, ensure_ascii=False),
                    json.dumps(notice.sourcePages, ensure_ascii=False),
                    notice.reviewNotes,
                    notice.publishedByRole,
                    1 if notice.isVerifiedGovernment else 0,
                    1 if notice.isAiSummary else 0,
                    notice.publishedAt,
                ),
            )

            self.conn.execute(
                """
                INSERT INTO feed_posts (
                    id, post_type, reference_id, title, summary, summary_ne,
                    category, issuing_authority, source_url, location, status,
                    is_ai_summary, is_verified_government, created_at, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    feed_post_id,
                    FeedPostType.OFFICIAL_SOURCE_NOTICE.value,
                    notice.id,
                    notice.title,
                    notice.summaryEn,
                    notice.summaryNe,
                    notice.noticeType,
                    notice.issuingAuthority,
                    notice.sourceUrl,
                    notice.location,
                    "published",
                    1,
                    1 if notice.isVerifiedGovernment else 0,
                    notice.publishedAt,
                    json.dumps(metadata, ensure_ascii=False),
                ),
            )

        return notice, feed_post_id

    def get_notice(self, notice_id: str) -> Optional[NoticeRecord]:
        """Retrieve a published notice by ID."""
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM notices WHERE id = ?", (notice_id,)
            ).fetchone()
        if not row:
            return None
        return NoticeRecord(
            id=row["id"],
            documentId=row["document_id"],
            fileName=row["file_name"],
            pageCount=row["page_count"],
            sourceUrl=row["source_url"],
            noticeType=row["notice_type"],
            title=row["title"],
            issuingAuthority=row["issuing_authority"],
            publishedDate=row["published_date"],
            deadline=row["deadline"],
            projectName=row["project_name"],
            location=row["location"],
            budgetText=row["budget_text"],
            tenderReference=row["tender_reference"],
            summaryEn=row["summary_en"],
            summaryNe=row["summary_ne"],
            keyPoints=json.loads(row["key_points_json"]),
            missingFields=json.loads(row["missing_fields_json"]),
            uncertainties=json.loads(row["uncertainties_json"]),
            sourcePages=json.loads(row["source_pages_json"]),
            reviewNotes=row["review_notes"],
            publishedByRole=row["published_by_role"],
            isVerifiedGovernment=bool(row["is_verified_government"]),
            isAiSummary=bool(row["is_ai_summary"]),
            publishedAt=row["published_at"],
        )

    def create_issue_report(
        self, payload: IssueCreateRequest
    ) -> tuple[IssueReportRecord, Optional[str], Optional[FeedPost]]:
        """Persist a citizen-confirmed issue report with status awaiting_review (held from public feed until approved)."""
        report_id = f"issue_{uuid.uuid4().hex[:12]}"
        created_at = utc_now_iso()

        image_storage_path = self.resolve_issue_image_path(payload.imageRef)
        has_image = image_storage_path is not None
        safe_image_ref = payload.imageRef if has_image else None

        summary = (payload.summary or "").strip() or payload.description.strip()[:160]
        location_parts = [p for p in [payload.ward, payload.landmark, payload.locationText] if p]
        combined_location = ", ".join(location_parts) if location_parts else None

        report = IssueReportRecord(
            id=report_id,
            category=payload.category,
            summary=summary,
            description=payload.description.strip(),
            ward=payload.ward,
            landmark=payload.landmark,
            locationText=payload.locationText,
            hasImage=has_image,
            status="awaiting_review",
            createdAt=created_at,
        )

        with self._lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO issue_reports (
                    id, category, summary, description, ward, landmark,
                    location_text, image_ref, image_storage_path, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report.id,
                    report.category.value,
                    report.summary,
                    report.description,
                    report.ward,
                    report.landmark,
                    report.locationText,
                    safe_image_ref,
                    image_storage_path,
                    report.status,
                    report.createdAt,
                ),
            )

        return report, None, None

    def _row_to_issue_report(self, row: sqlite3.Row) -> IssueReportRecord:
        return IssueReportRecord(
            id=row["id"],
            category=IssueCategory(row["category"]),
            summary=row["summary"],
            description=row["description"],
            ward=row["ward"],
            landmark=row["landmark"],
            locationText=row["location_text"],
            hasImage=row["image_storage_path"] is not None,
            status=row["status"],
            rejectionReason=row["rejection_reason"],
            moderatedAt=row["moderated_at"],
            createdAt=row["created_at"],
        )

    def get_issue_image_info(self, issue_id: str) -> Optional[tuple[Path, str]]:
        """Return (image_path, report_status) for an issue report if an image exists on disk."""
        with self._lock:
            row = self.conn.execute(
                "SELECT image_storage_path, status FROM issue_reports WHERE id = ?",
                (issue_id,),
            ).fetchone()
        if not row or not row["image_storage_path"]:
            return None
        path = Path(row["image_storage_path"])
        if not path.is_file():
            return None
        return path, str(row["status"])

    def list_pending_issues(self, limit: int = 50) -> List[IssueReportRecord]:
        """Return citizen issue reports awaiting moderator review, newest first."""
        with self._lock:
            rows = self.conn.execute(
                """
                SELECT * FROM issue_reports
                WHERE status = 'awaiting_review'
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [self._row_to_issue_report(row) for row in rows]

    def list_moderation_issues(
        self, status_filter: Optional[str] = None, limit: int = 100
    ) -> tuple[List[IssueReportRecord], IssueModerationStats]:
        """Return issue reports for moderation (optionally filtered by status) and aggregate counts."""
        with self._lock:
            counts_rows = self.conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM issue_reports GROUP BY status"
            ).fetchall()
            counts = {row["status"]: int(row["cnt"]) for row in counts_rows}
            stats = IssueModerationStats(
                pending=counts.get("awaiting_review", 0),
                approved=counts.get("approved", 0),
                rejected=counts.get("rejected", 0),
                total=sum(counts.values()),
            )

            if status_filter and status_filter != "all":
                rows = self.conn.execute(
                    """
                    SELECT * FROM issue_reports
                    WHERE status = ?
                    ORDER BY COALESCE(moderated_at, created_at) DESC, created_at DESC
                    LIMIT ?
                    """,
                    (status_filter, limit),
                ).fetchall()
            else:
                rows = self.conn.execute(
                    """
                    SELECT * FROM issue_reports
                    ORDER BY COALESCE(moderated_at, created_at) DESC, created_at DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()

        return [self._row_to_issue_report(row) for row in rows], stats

    def moderate_issue_report(
        self, issue_id: str, action: str, reason: Optional[str] = None
    ) -> Optional[tuple[IssueReportRecord, Optional[str], Optional[FeedPost]]]:
        """Approve or reject a citizen issue report. Approving publishes it to feed_posts."""
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM issue_reports WHERE id = ?", (issue_id,)
            ).fetchone()
            if not row:
                return None

            new_status = "approved" if action == "approve" else "rejected"
            cleaned_reason = reason.strip() if (action == "reject" and reason and reason.strip()) else None
            moderated_at = utc_now_iso()

            report = IssueReportRecord(
                id=row["id"],
                category=IssueCategory(row["category"]),
                summary=row["summary"],
                description=row["description"],
                ward=row["ward"],
                landmark=row["landmark"],
                locationText=row["location_text"],
                hasImage=row["image_storage_path"] is not None,
                status=new_status,
                rejectionReason=cleaned_reason,
                moderatedAt=moderated_at,
                createdAt=row["created_at"],
            )

            feed_post_id: Optional[str] = None
            feed_item: Optional[FeedPost] = None

            with self.conn:
                self.conn.execute(
                    """
                    UPDATE issue_reports
                    SET status = ?, rejection_reason = ?, moderated_at = ?
                    WHERE id = ?
                    """,
                    (new_status, cleaned_reason, moderated_at, issue_id),
                )

                if action == "approve":
                    existing = self.conn.execute(
                        "SELECT * FROM feed_posts WHERE reference_id = ? AND post_type = ?",
                        (issue_id, FeedPostType.CITIZEN_ISSUE_REPORT.value),
                    ).fetchone()
                    if existing:
                        feed_post_id = existing["id"]
                        feed_item = FeedPost(
                            id=existing["id"],
                            postType=FeedPostType(existing["post_type"]),
                            referenceId=existing["reference_id"],
                            title=existing["title"],
                            summary=existing["summary"],
                            summaryNe=existing["summary_ne"],
                            category=existing["category"],
                            issuingAuthority=existing["issuing_authority"],
                            sourceUrl=existing["source_url"],
                            location=existing["location"],
                            status=existing["status"],
                            isAiSummary=bool(existing["is_ai_summary"]),
                            isVerifiedGovernment=bool(existing["is_verified_government"]),
                            createdAt=existing["created_at"],
                            metadata=json.loads(existing["metadata_json"]),
                        )
                    else:
                        feed_post_id = f"post_{uuid.uuid4().hex[:12]}"
                        location_parts = [
                            p for p in [report.ward, report.landmark, report.locationText] if p
                        ]
                        combined_location = ", ".join(location_parts) if location_parts else None
                        title = f"{report.category.value.replace('_', ' ').title()} report"
                        if report.ward:
                            title = f"{title} ({report.ward})"
                        metadata = {
                            "description": report.description,
                            "ward": report.ward,
                            "landmark": report.landmark,
                            "locationText": report.locationText,
                            "hasImage": report.hasImage,
                            "imageRef": row["image_ref"],
                            "disclaimer": report.disclaimer,
                        }
                        feed_item = FeedPost(
                            id=feed_post_id,
                            postType=FeedPostType.CITIZEN_ISSUE_REPORT,
                            referenceId=report.id,
                            title=title,
                            summary=report.summary,
                            summaryNe=None,
                            category=report.category.value,
                            issuingAuthority=None,
                            sourceUrl=None,
                            location=combined_location,
                            status=new_status,
                            isAiSummary=False,
                            isVerifiedGovernment=False,
                            createdAt=report.createdAt,
                            metadata=metadata,
                        )
                        self.conn.execute(
                            """
                            INSERT INTO feed_posts (
                                id, post_type, reference_id, title, summary, summary_ne,
                                category, issuing_authority, source_url, location, status,
                                is_ai_summary, is_verified_government, created_at, metadata_json
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                feed_item.id,
                                feed_item.postType.value,
                                feed_item.referenceId,
                                feed_item.title,
                                feed_item.summary,
                                feed_item.summaryNe,
                                feed_item.category,
                                feed_item.issuingAuthority,
                                feed_item.sourceUrl,
                                feed_item.location,
                                feed_item.status,
                                0,
                                0,
                                feed_item.createdAt,
                                json.dumps(feed_item.metadata, ensure_ascii=False),
                            ),
                        )
                else:
                    self.conn.execute(
                        "DELETE FROM feed_posts WHERE reference_id = ? AND post_type = ?",
                        (issue_id, FeedPostType.CITIZEN_ISSUE_REPORT.value),
                    )

            return report, feed_post_id, feed_item

    def list_feed_posts(
        self,
        post_type: Optional[FeedPostType] = None,
        ward: Optional[str] = None,
        limit: int = 50,
    ) -> List[FeedPost]:
        """Retrieve feed posts ordered newest-first, optionally filtered by postType and ward."""
        ward_norm = ward.strip().lower() if ward and ward.strip() else None
        fetch_limit = limit if ward_norm is None else max(limit * 5, 200)

        with self._lock:
            if post_type is not None:
                rows = self.conn.execute(
                    """
                    SELECT * FROM feed_posts
                    WHERE post_type = ?
                    ORDER BY created_at DESC
                    LIMIT ?
                    """,
                    (post_type.value, fetch_limit),
                ).fetchall()
            else:
                rows = self.conn.execute(
                    """
                    SELECT * FROM feed_posts
                    ORDER BY created_at DESC
                    LIMIT ?
                    """,
                    (fetch_limit,),
                ).fetchall()

        posts = [
            FeedPost(
                id=row["id"],
                postType=FeedPostType(row["post_type"]),
                referenceId=row["reference_id"],
                title=row["title"],
                summary=row["summary"],
                summaryNe=row["summary_ne"],
                category=row["category"],
                issuingAuthority=row["issuing_authority"],
                sourceUrl=row["source_url"],
                location=row["location"],
                status=row["status"],
                isAiSummary=bool(row["is_ai_summary"]),
                isVerifiedGovernment=bool(row["is_verified_government"]),
                createdAt=row["created_at"],
                metadata=json.loads(row["metadata_json"]),
            )
            for row in rows
        ]

        if ward_norm is not None:
            filtered: List[FeedPost] = []
            for post in posts:
                meta_ward = str(post.metadata.get("ward") or "").strip().lower()
                loc = (post.location or "").strip().lower()
                if meta_ward == ward_norm or ward_norm in loc or (
                    ward_norm.isdigit() and f"ward {ward_norm}" in (meta_ward or loc)
                ):
                    filtered.append(post)
                    if len(filtered) >= limit:
                        break
            return filtered

        return posts[:limit]

    def save_notice_question(
        self,
        notice_id: str,
        question: str,
        answer: str,
        cannot_answer: bool,
        evidence: List[Any],
    ) -> str:
        """Persist a notice-grounded Q&A record linked to notice_id."""
        question_id = f"qa_{uuid.uuid4().hex[:12]}"
        created_at = utc_now_iso()
        evidence_payload = [
            e.model_dump() if hasattr(e, "model_dump") else e for e in evidence
        ]
        with self._lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO questions (
                    id, notice_id, question, answer, cannot_answer, evidence_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    question_id,
                    notice_id,
                    question,
                    answer,
                    1 if cannot_answer else 0,
                    json.dumps(evidence_payload, ensure_ascii=False),
                    created_at,
                ),
            )
        return question_id


_repo_instance: Optional[WardWiseRepository] = None


def get_repository() -> WardWiseRepository:
    """Return singleton repository instance for the application."""
    global _repo_instance
    if _repo_instance is None:
        cfg = get_settings()
        _repo_instance = WardWiseRepository(
            database_path=cfg.DATABASE_PATH,
            upload_dir=cfg.UPLOAD_DIR,
        )
    return _repo_instance
