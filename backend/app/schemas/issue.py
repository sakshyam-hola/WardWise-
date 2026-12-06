"""Schemas for citizen issue analysis and reporting."""

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.feed import FeedPost


class IssueCategory(str, Enum):
    POTHOLE = "pothole"
    DRAINAGE = "drainage"
    WASTE = "waste"
    STREETLIGHT = "streetlight"
    FOOTPATH = "footpath"
    WATER_SUPPLY = "water_supply"
    OTHER = "other"


class IssueConfidence(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class IssueAnalysisResponse(BaseModel):
    """Response returned by POST /api/issues/analyze (does not create a report)."""

    category: IssueCategory = IssueCategory.OTHER
    summary: str
    missingDetails: List[str] = Field(default_factory=list)
    confidence: IssueConfidence = IssueConfidence.MEDIUM
    caveats: List[str] = Field(default_factory=list)
    imageRef: Optional[str] = None
    observations: List[str] = Field(default_factory=list)
    possibleImpact: Optional[str] = None
    complaintDraftEn: Optional[str] = None
    complaintDraftNe: Optional[str] = None


class IssueCreateRequest(BaseModel):
    """Citizen-confirmed report submitted to POST /api/issues."""

    description: str = Field(..., min_length=5, max_length=2000)
    category: IssueCategory
    summary: Optional[str] = Field(default=None, max_length=500)
    ward: Optional[str] = Field(default=None, max_length=100)
    landmark: Optional[str] = Field(default=None, max_length=200)
    locationText: Optional[str] = Field(default=None, max_length=300)
    imageRef: Optional[str] = Field(default=None, max_length=200)
    citizenConfirmed: bool = True


class IssueReportRecord(BaseModel):
    """Persisted citizen issue report."""

    id: str
    category: IssueCategory
    summary: str
    description: str
    ward: Optional[str] = None
    landmark: Optional[str] = None
    locationText: Optional[str] = None
    hasImage: bool = False
    status: str = "awaiting_review"
    rejectionReason: Optional[str] = None
    moderatedAt: Optional[str] = None
    disclaimer: str = "Citizen-submitted prototype report awaiting review. Not an official municipal submission."
    createdAt: str


class IssueCreateResponse(BaseModel):
    """Response returned by POST /api/issues."""

    item: Optional[FeedPost] = None
    report: IssueReportRecord
    feedPostId: Optional[str] = None


class IssueModerationRequest(BaseModel):
    """Admin moderation action for a pending citizen issue report."""

    action: str = Field(..., pattern="^(approve|reject)$")
    reason: Optional[str] = Field(default=None, max_length=500)


class IssueModerationResponse(BaseModel):
    """Response returned by POST /api/issues/{issue_id}/moderate."""

    report: IssueReportRecord
    item: Optional[FeedPost] = None
    feedPostId: Optional[str] = None


class IssueModerationStats(BaseModel):
    """Moderation queue and history counts."""

    pending: int = 0
    approved: int = 0
    rejected: int = 0
    total: int = 0


class IssueModerationListResponse(BaseModel):
    """Response returned by GET /api/issues/moderation."""

    items: List[IssueReportRecord] = Field(default_factory=list)
    stats: IssueModerationStats
