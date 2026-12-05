export type IssueCategory =
  | 'pothole'
  | 'drainage'
  | 'waste'
  | 'streetlight'
  | 'footpath'
  | 'water_supply'
  | 'other';

export const ISSUE_CATEGORY_LABELS: Record<IssueCategory, string> = {
  pothole: 'Pothole',
  drainage: 'Drainage',
  waste: 'Waste',
  streetlight: 'Streetlight',
  footpath: 'Footpath',
  water_supply: 'Water supply',
  other: 'Other',
};

export interface NoticeExtraction {
  noticeType: string | null;
  title: string | null;
  issuingAuthority: string | null;
  publishedDate: string | null;
  deadline: string | null;
  projectName: string | null;
  location: string | null;
  budgetText: string | null;
  tenderReference: string | null;
  summaryEn: string | null;
  summaryNe: string | null;
  keyPoints: string[];
  missingFields: string[];
  uncertainties: string[];
  sourcePages: number[];
}

export interface NoticeAnalyzeResponse {
  draftId?: string;
  fileName?: string;
  sourceUrl?: string | null;
  extraction: NoticeExtraction;
}

export interface NoticePublishRequest {
  draftId?: string;
  sourceUrl: string;
  fileName?: string;
  extraction: NoticeExtraction;
}

export interface NoticeEvidence {
  page: number | null;
  section?: string | null;
  quote: string;
}

export interface NoticeQuestionResponse {
  answer: string;
  cannotAnswer: boolean;
  evidence: NoticeEvidence[];
}

export type ConfidenceLevel = 'low' | 'medium' | 'high';

export interface IssueAnalysisResponse {
  category: IssueCategory;
  summary: string;
  missingDetails: string[];
  confidence: ConfidenceLevel;
  caveats: string[];
}

export interface CreateIssueRequest {
  description: string;
  location: string;
  ward?: string;
  category: IssueCategory;
  aiSummary?: string;
  photoFile?: File | null;
  confirmedByCitizen: boolean;
}

export interface OfficialNoticeFeedItem {
  id: string;
  recordType: 'official_source_notice';
  createdAt: string;
  importedAt?: string;
  sourceUrl: string;
  fileName?: string;
  aiSummaryLabel: string;
  extraction: NoticeExtraction;
}

export interface CitizenIssueFeedItem {
  id: string;
  recordType: 'citizen_issue_report';
  createdAt: string;
  status: 'awaiting_review' | string;
  category: IssueCategory;
  description: string;
  aiSummary: string | null;
  location: string;
  ward: string | null;
  photoUrl: string | null;
  hasImage?: boolean;
  imageRef?: string | null;
  citizenLabel: string;
}

export type FeedItem = OfficialNoticeFeedItem | CitizenIssueFeedItem;

export type FeedFilterType = 'all' | 'official_source_notice' | 'citizen_issue_report';

/** Backend FeedPost schema returned by GET /api/feed and POST /api/issues. */
export interface BackendFeedPost {
  id: string;
  postType: 'official_source_notice' | 'citizen_issue_report';
  referenceId: string;
  title: string;
  summary: string;
  summaryNe?: string | null;
  category?: string | null;
  issuingAuthority?: string | null;
  sourceUrl?: string | null;
  location?: string | null;
  status: string;
  isAiSummary?: boolean;
  isVerifiedGovernment?: boolean;
  createdAt: string;
  metadata?: Record<string, unknown>;
}

/** Backend NoticeRecord schema returned by POST /api/notices/publish and GET /api/notices/{id}. */
export interface BackendNoticeRecord {
  id: string;
  documentId: string;
  fileName: string;
  pageCount: number;
  sourceUrl?: string | null;
  noticeType: string;
  title: string;
  issuingAuthority?: string | null;
  publishedDate?: string | null;
  deadline?: string | null;
  projectName?: string | null;
  location?: string | null;
  budgetText?: string | null;
  tenderReference?: string | null;
  summaryEn: string;
  summaryNe?: string;
  keyPoints?: string[];
  missingFields?: string[];
  uncertainties?: string[];
  sourcePages?: number[];
  reviewNotes?: string | null;
  publishedByRole?: string;
  isVerifiedGovernment?: boolean;
  isAiSummary?: boolean;
  publishedAt: string;
}
