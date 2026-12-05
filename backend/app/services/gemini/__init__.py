"""WardWise Gemini AI service layer."""

from .document_extraction import (
    DocumentExtractionResult,
    ExtractedPage,
    extractNoticeFromFile,
    extract_notice_from_file,
)
from .gemini_service import (
    GeminiConfigurationError,
    GeminiRateLimitError,
    GeminiResponseError,
    GeminiServiceError,
    create_gemini_client,
)
from .issue_classification import (
    IssueClassificationDetailedResult,
    IssueClassificationResult,
    classifyIssue,
    classify_issue,
)
from .notice_analysis import (
    NoticeAnalysisResult,
    PDFProcessingError,
    analyzeNotice,
    analyze_notice,
    extract_text_from_pdf,
)
from .notice_qa import (
    NoticeEvidence,
    NoticeQADetailedResult,
    NoticeQAResult,
    answerNoticeQuestion,
    answer_notice_question,
)

__all__ = [
    "DocumentExtractionResult",
    "ExtractedPage",
    "GeminiConfigurationError",
    "GeminiRateLimitError",
    "GeminiResponseError",
    "GeminiServiceError",
    "IssueClassificationDetailedResult",
    "IssueClassificationResult",
    "NoticeAnalysisResult",
    "NoticeEvidence",
    "NoticeQADetailedResult",
    "NoticeQAResult",
    "PDFProcessingError",
    "analyzeNotice",
    "analyze_notice",
    "answerNoticeQuestion",
    "answer_notice_question",
    "classifyIssue",
    "classify_issue",
    "create_gemini_client",
    "extractNoticeFromFile",
    "extract_notice_from_file",
    "extract_text_from_pdf",
]
