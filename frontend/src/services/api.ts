import type {
  BackendFeedPost,
  BackendNoticeRecord,
  CitizenIssueFeedItem,
  CreateIssueRequest,
  FeedFilterType,
  FeedItem,
  IssueAnalysisResponse,
  IssueCategory,
  NoticeAnalyzeResponse,
  NoticeExtraction,
  NoticePublishRequest,
  NoticeQuestionResponse,
  OfficialNoticeFeedItem,
} from '../types/wardwise';
import {
  buildMockIssueAnalysis,
  buildMockNoticeAnswer,
  buildMockNoticeExtraction,
  INITIAL_MOCK_FEED,
} from './mockData';

const ENV = (import.meta as { env?: Record<string, string | undefined> }).env || {};
const RAW_BASE_URL = ENV.VITE_API_BASE_URL || 'http://localhost:8000';
export const API_BASE_URL = RAW_BASE_URL.replace(/\/+$/, '');

const ENV_USE_MOCK = String(ENV.VITE_USE_MOCK_API || '').toLowerCase() === 'true';

const ALLOWED_ISSUE_CATEGORIES = new Set<IssueCategory>([
  'pothole',
  'drainage',
  'waste',
  'streetlight',
  'footpath',
  'water_supply',
  'other',
]);

let mockModeOverride: boolean | null = null;
let mockFeedStore: FeedItem[] = [...INITIAL_MOCK_FEED];

export function isMockModeEnabled(): boolean {
  if (mockModeOverride !== null) {
    return mockModeOverride;
  }
  return ENV_USE_MOCK;
}

export function setMockModeOverride(enabled: boolean | null): void {
  mockModeOverride = enabled;
}

export class ApiError extends Error {
  status?: number;
  isNetworkError: boolean;

  constructor(message: string, status?: number, isNetworkError = false) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.isNetworkError = isNetworkError;
  }
}

interface FastApiValidationItem {
  loc?: Array<string | number>;
  msg?: string;
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const data = (await response.json()) as {
      detail?: string | FastApiValidationItem[];
      message?: string;
      error?: string;
    };

    if (typeof data.detail === 'string' && data.detail.trim()) {
      return data.detail;
    }
    if (Array.isArray(data.detail) && data.detail.length > 0) {
      const formatted = data.detail
        .map((item) => {
          const field = item.loc && item.loc.length > 0 ? item.loc[item.loc.length - 1] : null;
          return field && item.msg ? `${String(field)}: ${item.msg}` : item.msg;
        })
        .filter(Boolean)
        .join('; ');
      if (formatted) {
        return formatted;
      }
    }
    if (typeof data.message === 'string' && data.message.trim()) {
      return data.message;
    }
    if (typeof data.error === 'string' && data.error.trim()) {
      return data.error;
    }
  } catch {
    // Ignore non-JSON error bodies and fall back to status text
  }

  if (response.status === 401 || response.status === 403) {
    return `Authorization required (${response.status}). Check demo-admin credentials.`;
  }
  if (response.status === 413) {
    return 'Uploaded file is too large for the backend limit.';
  }
  return `Request failed with status ${response.status}`;
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, init);
  } catch {
    throw new ApiError(
      `Unable to reach backend at ${API_BASE_URL}. You can switch to Demo/Mock Mode to preview the UI.`,
      undefined,
      true
    );
  }

  if (!response.ok) {
    const message = await parseErrorMessage(response);
    throw new ApiError(message, response.status, false);
  }

  try {
    return (await response.json()) as T;
  } catch {
    throw new ApiError('Backend returned an invalid JSON response.', response.status, false);
  }
}

function normalizeNoticeExtraction(raw: Partial<NoticeExtraction> | undefined): NoticeExtraction {
  const safe = raw || {};
  return {
    noticeType: safe.noticeType ?? null,
    title: safe.title ?? null,
    issuingAuthority: safe.issuingAuthority ?? null,
    publishedDate: safe.publishedDate ?? null,
    deadline: safe.deadline ?? null,
    projectName: safe.projectName ?? null,
    location: safe.location ?? null,
    budgetText: safe.budgetText ?? null,
    tenderReference: safe.tenderReference ?? null,
    summaryEn: safe.summaryEn ?? null,
    summaryNe: safe.summaryNe ?? null,
    keyPoints: Array.isArray(safe.keyPoints) ? safe.keyPoints : [],
    missingFields: Array.isArray(safe.missingFields) ? safe.missingFields : [],
    uncertainties: Array.isArray(safe.uncertainties) ? safe.uncertainties : [],
    sourcePages: Array.isArray(safe.sourcePages) ? safe.sourcePages : [],
  };
}

function readString(val: unknown): string | null {
  return typeof val === 'string' && val.trim() !== '' ? val : null;
}

function readStringArray(val: unknown): string[] {
  return Array.isArray(val) ? val.filter((v): v is string => typeof v === 'string') : [];
}

function readNumberArray(val: unknown): number[] {
  return Array.isArray(val) ? val.filter((v): v is number => typeof v === 'number') : [];
}

export function adaptBackendNoticeRecord(record: BackendNoticeRecord): OfficialNoticeFeedItem {
  return {
    id: record.id,
    recordType: 'official_source_notice',
    createdAt: record.publishedAt,
    importedAt: record.publishedAt,
    sourceUrl: record.sourceUrl || '',
    fileName: record.fileName,
    aiSummaryLabel: record.isAiSummary === false ? 'Reviewed Notice Summary' : 'AI-Generated Summary',
    extraction: normalizeNoticeExtraction({
      noticeType: record.noticeType,
      title: record.title,
      issuingAuthority: record.issuingAuthority ?? null,
      publishedDate: record.publishedDate ?? null,
      deadline: record.deadline ?? null,
      projectName: record.projectName ?? null,
      location: record.location ?? null,
      budgetText: record.budgetText ?? null,
      tenderReference: record.tenderReference ?? null,
      summaryEn: record.summaryEn,
      summaryNe: record.summaryNe ?? null,
      keyPoints: record.keyPoints ?? [],
      missingFields: record.missingFields ?? [],
      uncertainties: record.uncertainties ?? [],
      sourcePages: record.sourcePages ?? [],
    }),
  };
}

export function adaptBackendFeedPost(post: BackendFeedPost): FeedItem {
  const meta = post.metadata || {};

  if (post.postType === 'official_source_notice') {
    return {
      id: post.referenceId || post.id,
      recordType: 'official_source_notice',
      createdAt: post.createdAt,
      importedAt: post.createdAt,
      sourceUrl: post.sourceUrl || '',
      fileName: readString(meta.fileName) ?? undefined,
      aiSummaryLabel: post.isAiSummary ? 'AI-Generated Summary' : 'Reviewed Notice Summary',
      extraction: normalizeNoticeExtraction({
        noticeType: readString(meta.noticeType) ?? post.category ?? null,
        title: post.title,
        issuingAuthority: post.issuingAuthority ?? null,
        publishedDate: readString(meta.publishedDate),
        deadline: readString(meta.deadline),
        projectName: readString(meta.projectName),
        location: post.location ?? null,
        budgetText: readString(meta.budgetText),
        tenderReference: readString(meta.tenderReference),
        summaryEn: post.summary || null,
        summaryNe: post.summaryNe ?? null,
        keyPoints: readStringArray(meta.keyPoints),
        missingFields: readStringArray(meta.missingFields),
        uncertainties: readStringArray(meta.uncertainties),
        sourcePages: readNumberArray(meta.sourcePages),
      }),
    };
  }

  const rawCategory = (post.category || 'other') as IssueCategory;
  const category = ALLOWED_ISSUE_CATEGORIES.has(rawCategory) ? rawCategory : 'other';
  const description = readString(meta.description) || post.summary || '';
  const imageRef = readString(meta.imageRef);
  const hasImage = Boolean(meta.hasImage) || Boolean(imageRef);

  return {
    id: post.id,
    recordType: 'citizen_issue_report',
    createdAt: post.createdAt,
    status: post.status || 'awaiting_review',
    category,
    description,
    aiSummary: post.summary || null,
    location: post.location || readString(meta.locationText) || 'Not specified',
    ward: readString(meta.ward),
    // Backend intentionally does not expose public image URLs for citizen privacy;
    // preserve imageRef/hasImage without creating broken <img> URLs.
    photoUrl: null,
    hasImage,
    imageRef,
    citizenLabel: readString(meta.disclaimer) || 'Citizen-submitted · Awaiting review',
  };
}

export function normalizeFeedItem(raw: FeedItem | BackendFeedPost): FeedItem {
  if ('postType' in raw) {
    return adaptBackendFeedPost(raw);
  }
  if (raw.recordType === 'official_source_notice') {
    return {
      ...raw,
      aiSummaryLabel: raw.aiSummaryLabel || 'AI-Generated Summary',
      extraction: normalizeNoticeExtraction(raw.extraction),
    };
  }
  return {
    ...raw,
    status: raw.status || 'awaiting_review',
    category: ALLOWED_ISSUE_CATEGORIES.has(raw.category) ? raw.category : 'other',
    aiSummary: raw.aiSummary ?? null,
    ward: raw.ward ?? null,
    photoUrl: raw.photoUrl ?? null,
    hasImage: raw.hasImage ?? Boolean(raw.photoUrl || raw.imageRef),
    imageRef: raw.imageRef ?? null,
    citizenLabel: raw.citizenLabel || 'Citizen-submitted · Awaiting review',
  };
}

export async function getFeed(params?: {
  type?: FeedFilterType;
  ward?: string;
}): Promise<{ items: FeedItem[]; isMock: boolean }> {
  if (isMockModeEnabled()) {
    let items = [...mockFeedStore];
    if (params?.type && params.type !== 'all') {
      items = items.filter((item) => item.recordType === params.type);
    }
    if (params?.ward && params.ward !== 'all') {
      const wardLower = params.ward.toLowerCase();
      items = items.filter((item) => {
        if (item.recordType === 'official_source_notice') {
          return (item.extraction.location || '').toLowerCase().includes(wardLower);
        }
        return (
          (item.ward || '').toLowerCase().includes(wardLower) ||
          item.location.toLowerCase().includes(wardLower)
        );
      });
    }
    return { items, isMock: true };
  }

  const search = new URLSearchParams();
  if (params?.type && params.type !== 'all') {
    search.set('type', params.type);
  }
  if (params?.ward && params.ward !== 'all') {
    search.set('ward', params.ward);
  }
  const query = search.toString() ? `?${search.toString()}` : '';
  const data = await requestJson<
    Array<FeedItem | BackendFeedPost> | { items: Array<FeedItem | BackendFeedPost> }
  >(`/api/feed${query}`);
  const rawItems = Array.isArray(data) ? data : data.items || [];
  return { items: rawItems.map(normalizeFeedItem), isMock: false };
}

export async function getNoticeById(
  noticeId: string
): Promise<{ item: OfficialNoticeFeedItem | null; isMock: boolean }> {
  if (isMockModeEnabled()) {
    const found = mockFeedStore.find(
      (item): item is OfficialNoticeFeedItem =>
        item.recordType === 'official_source_notice' && item.id === noticeId
    );
    return { item: found ?? null, isMock: true };
  }

  const raw = await requestJson<BackendNoticeRecord | OfficialNoticeFeedItem>(
    `/api/notices/${encodeURIComponent(noticeId)}`
  );
  if ('recordType' in raw) {
    return { item: normalizeFeedItem(raw) as OfficialNoticeFeedItem, isMock: false };
  }
  return { item: adaptBackendNoticeRecord(raw), isMock: false };
}

export async function analyzeNotice(
  file: File,
  sourceUrl?: string
): Promise<{ data: NoticeAnalyzeResponse; isMock: boolean }> {
  if (isMockModeEnabled()) {
    await new Promise((r) => setTimeout(r, 500));
    return { data: buildMockNoticeExtraction(file, sourceUrl), isMock: true };
  }

  // Do NOT set Content-Type manually; browser sets multipart/form-data boundary
  const formData = new FormData();
  formData.append('file', file);
  formData.append('language', 'both');
  if (sourceUrl && sourceUrl.trim()) {
    formData.append('sourceUrl', sourceUrl.trim());
  }

  const raw = await requestJson<NoticeAnalyzeResponse | NoticeExtraction>('/api/notices/analyze', {
    method: 'POST',
    body: formData,
  });

  if ('extraction' in raw) {
    return {
      data: {
        draftId: raw.draftId,
        fileName: raw.fileName || file.name,
        sourceUrl: raw.sourceUrl ?? (sourceUrl || null),
        extraction: normalizeNoticeExtraction(raw.extraction),
      },
      isMock: false,
    };
  }

  return {
    data: {
      fileName: file.name,
      sourceUrl: sourceUrl || null,
      extraction: normalizeNoticeExtraction(raw),
    },
    isMock: false,
  };
}

export async function publishNotice(
  payload: NoticePublishRequest,
  adminRole = 'demo-admin'
): Promise<{ item: OfficialNoticeFeedItem; isMock: boolean }> {
  if (isMockModeEnabled()) {
    await new Promise((r) => setTimeout(r, 350));
    const created: OfficialNoticeFeedItem = {
      id: `demo-notice-${Date.now()}`,
      recordType: 'official_source_notice',
      createdAt: new Date().toISOString(),
      importedAt: new Date().toISOString(),
      sourceUrl: payload.sourceUrl,
      fileName: payload.fileName,
      aiSummaryLabel: 'Demo Mock Summary (Reviewed in UI)',
      extraction: payload.extraction,
    };
    mockFeedStore = [created, ...mockFeedStore];
    return { item: created, isMock: true };
  }

  const raw = await requestJson<
    | OfficialNoticeFeedItem
    | BackendNoticeRecord
    | { item?: OfficialNoticeFeedItem | BackendNoticeRecord; notice?: BackendNoticeRecord }
  >('/api/notices/publish', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-Admin-Role': adminRole,
    },
    body: JSON.stringify(payload),
  });

  const candidate =
    'notice' in raw && raw.notice
      ? raw.notice
      : 'item' in raw && raw.item
        ? raw.item
        : (raw as OfficialNoticeFeedItem | BackendNoticeRecord);

  if ('recordType' in candidate) {
    return { item: normalizeFeedItem(candidate) as OfficialNoticeFeedItem, isMock: false };
  }
  return { item: adaptBackendNoticeRecord(candidate), isMock: false };
}

export async function askNoticeQuestion(
  noticeId: string,
  question: string
): Promise<{ data: NoticeQuestionResponse; isMock: boolean }> {
  if (isMockModeEnabled()) {
    await new Promise((r) => setTimeout(r, 400));
    return {
      data: buildMockNoticeAnswer(noticeId, question, mockFeedStore),
      isMock: true,
    };
  }

  const raw = await requestJson<Partial<NoticeQuestionResponse>>(
    `/api/notices/${encodeURIComponent(noticeId)}/ask`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ question }),
    }
  );

  return {
    data: {
      answer: raw.answer || 'The source document does not specify this.',
      cannotAnswer: Boolean(raw.cannotAnswer),
      evidence: Array.isArray(raw.evidence) ? raw.evidence : [],
    },
    isMock: false,
  };
}

export async function analyzeIssue(
  description: string,
  location: string,
  photoFile?: File | null
): Promise<{ data: IssueAnalysisResponse; isMock: boolean }> {
  if (isMockModeEnabled()) {
    await new Promise((r) => setTimeout(r, 450));
    return { data: buildMockIssueAnalysis(description, location), isMock: true };
  }

  // Do NOT set Content-Type manually; browser sets multipart/form-data boundary
  const formData = new FormData();
  formData.append('description', description);
  formData.append('location', location);
  if (photoFile) {
    formData.append('image', photoFile);
  }

  const raw = await requestJson<Partial<IssueAnalysisResponse>>('/api/issues/analyze', {
    method: 'POST',
    body: formData,
  });

  const category =
    raw.category && ALLOWED_ISSUE_CATEGORIES.has(raw.category) ? raw.category : 'other';

  return {
    data: {
      category,
      summary: raw.summary || '',
      missingDetails: Array.isArray(raw.missingDetails) ? raw.missingDetails : [],
      confidence: raw.confidence || 'medium',
      caveats: Array.isArray(raw.caveats) ? raw.caveats : [],
    },
    isMock: false,
  };
}

export async function createIssue(
  payload: CreateIssueRequest
): Promise<{ item: CitizenIssueFeedItem; isMock: boolean }> {
  if (isMockModeEnabled()) {
    await new Promise((r) => setTimeout(r, 350));
    const created: CitizenIssueFeedItem = {
      id: `demo-issue-${Date.now()}`,
      recordType: 'citizen_issue_report',
      createdAt: new Date().toISOString(),
      status: 'awaiting_review',
      category: payload.category,
      description: payload.description,
      aiSummary: payload.aiSummary || null,
      location: payload.location,
      ward: payload.ward || null,
      photoUrl: payload.photoFile ? URL.createObjectURL(payload.photoFile) : null,
      citizenLabel: 'Citizen-submitted · Awaiting review',
    };
    mockFeedStore = [created, ...mockFeedStore];
    return { item: created, isMock: true };
  }

  // Do NOT set Content-Type manually; browser sets multipart/form-data boundary
  const formData = new FormData();
  formData.append('description', payload.description);
  formData.append('location', payload.location);
  formData.append('category', payload.category);
  formData.append('confirmedByCitizen', String(payload.confirmedByCitizen));
  if (payload.ward) {
    formData.append('ward', payload.ward);
  }
  if (payload.aiSummary) {
    formData.append('aiSummary', payload.aiSummary);
  }
  if (payload.photoFile) {
    formData.append('image', payload.photoFile);
  }

  const raw = await requestJson<
    | CitizenIssueFeedItem
    | BackendFeedPost
    | { item: CitizenIssueFeedItem | BackendFeedPost }
  >('/api/issues', {
    method: 'POST',
    body: formData,
  });

  const item = 'item' in raw ? raw.item : raw;
  return { item: normalizeFeedItem(item) as CitizenIssueFeedItem, isMock: false };
}
