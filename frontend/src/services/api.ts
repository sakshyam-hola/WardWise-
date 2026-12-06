import type {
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

const RAW_BASE_URL =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) || 'http://localhost:8000';
export const API_BASE_URL = RAW_BASE_URL.replace(/\/+$/, '');

const ENV_USE_MOCK = String(import.meta.env.VITE_USE_MOCK_API || '').toLowerCase() === 'true';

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

function asStringArray(value: unknown): string[] {
  return Array.isArray(value) ? value.map((v) => String(v)) : [];
}

function asNumberArray(value: unknown): number[] {
  return Array.isArray(value)
    ? value.map((v) => Number(v)).filter((n) => Number.isFinite(n))
    : [];
}

export function isSafeHttpUrl(url: string | null | undefined): boolean {
  if (!url) return false;
  return /^https?:\/\/.+/i.test(url.trim());
}

function normalizeNoticeRecord(raw: Record<string, unknown>): OfficialNoticeFeedItem {
  const extraction = normalizeNoticeExtraction({
    noticeType: (raw.noticeType as string | null | undefined) ?? null,
    title: (raw.title as string | null | undefined) ?? null,
    issuingAuthority: (raw.issuingAuthority as string | null | undefined) ?? null,
    publishedDate: (raw.publishedDate as string | null | undefined) ?? null,
    deadline: (raw.deadline as string | null | undefined) ?? null,
    projectName: (raw.projectName as string | null | undefined) ?? null,
    location: (raw.location as string | null | undefined) ?? null,
    budgetText: (raw.budgetText as string | null | undefined) ?? null,
    tenderReference: (raw.tenderReference as string | null | undefined) ?? null,
    summaryEn: (raw.summaryEn as string | null | undefined) ?? null,
    summaryNe: (raw.summaryNe as string | null | undefined) ?? null,
    keyPoints: asStringArray(raw.keyPoints),
    missingFields: asStringArray(raw.missingFields),
    uncertainties: asStringArray(raw.uncertainties),
    sourcePages: asNumberArray(raw.sourcePages),
  });

  return {
    id: String(raw.id || ''),
    recordType: 'official_source_notice',
    createdAt: String(raw.publishedAt || raw.createdAt || new Date().toISOString()),
    importedAt: raw.publishedAt ? String(raw.publishedAt) : undefined,
    sourceUrl: String(raw.sourceUrl || ''),
    fileName: raw.fileName ? String(raw.fileName) : undefined,
    aiSummaryLabel: 'AI-Generated Summary',
    extraction,
  };
}

function normalizeFeedItem(raw: FeedItem | Record<string, unknown>): FeedItem {
  const obj = raw as Record<string, unknown>;

  // Already in frontend FeedItem shape (e.g., mock mode)
  if (obj.recordType === 'official_source_notice') {
    const notice = obj as unknown as OfficialNoticeFeedItem;
    return {
      ...notice,
      aiSummaryLabel: notice.aiSummaryLabel || 'AI-Generated Summary',
      extraction: normalizeNoticeExtraction(notice.extraction),
    };
  }
  if (obj.recordType === 'citizen_issue_report') {
    const issue = obj as unknown as CitizenIssueFeedItem;
    return {
      ...issue,
      status: issue.status || 'awaiting_review',
      category: ALLOWED_ISSUE_CATEGORIES.has(issue.category) ? issue.category : 'other',
      aiSummary: issue.aiSummary ?? null,
      ward: issue.ward ?? null,
      photoUrl: issue.photoUrl ?? null,
      citizenLabel: issue.citizenLabel || 'Citizen-submitted · Awaiting review',
    };
  }

  // Backend FeedPost shape (uses postType + referenceId + metadata)
  const postType = String(obj.postType || '');
  const meta = (obj.metadata && typeof obj.metadata === 'object' ? obj.metadata : {}) as Record<
    string,
    unknown
  >;

  if (postType === 'official_source_notice') {
    const extraction = normalizeNoticeExtraction({
      noticeType: (meta.noticeType as string | null | undefined) ?? (obj.category as string | null | undefined) ?? null,
      title: (obj.title as string | null | undefined) ?? null,
      issuingAuthority: (obj.issuingAuthority as string | null | undefined) ?? null,
      publishedDate: (meta.publishedDate as string | null | undefined) ?? null,
      deadline: (meta.deadline as string | null | undefined) ?? null,
      projectName: (meta.projectName as string | null | undefined) ?? null,
      location: (obj.location as string | null | undefined) ?? null,
      budgetText: (meta.budgetText as string | null | undefined) ?? null,
      tenderReference: (meta.tenderReference as string | null | undefined) ?? null,
      summaryEn: (obj.summary as string | null | undefined) ?? null,
      summaryNe: (obj.summaryNe as string | null | undefined) ?? null,
      keyPoints: asStringArray(meta.keyPoints),
      missingFields: asStringArray(meta.missingFields),
      uncertainties: asStringArray(meta.uncertainties),
      sourcePages: asNumberArray(meta.sourcePages),
    });

    return {
      id: String(obj.referenceId || obj.id || ''),
      recordType: 'official_source_notice',
      createdAt: String(obj.createdAt || new Date().toISOString()),
      sourceUrl: String(obj.sourceUrl || ''),
      fileName: meta.fileName ? String(meta.fileName) : undefined,
      aiSummaryLabel: obj.isAiSummary ? 'AI-Generated Summary' : 'Notice Summary',
      extraction,
    };
  }

  const rawCategory = String(obj.category || 'other') as IssueCategory;
  return {
    id: String(obj.referenceId || obj.id || ''),
    recordType: 'citizen_issue_report',
    createdAt: String(obj.createdAt || new Date().toISOString()),
    status: String(obj.status || 'awaiting_review'),
    category: ALLOWED_ISSUE_CATEGORIES.has(rawCategory) ? rawCategory : 'other',
    description: String(meta.description || obj.summary || ''),
    aiSummary: obj.summary ? String(obj.summary) : null,
    location: String(obj.location || meta.locationText || 'Not specified'),
    ward: meta.ward ? String(meta.ward) : null,
    photoUrl: null,
    citizenLabel: 'Citizen-submitted · Awaiting review',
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
    Array<FeedItem | Record<string, unknown>> | { items: Array<FeedItem | Record<string, unknown>> }
  >(`/api/feed${query}`);
  const rawItems = Array.isArray(data) ? data : data.items || [];
  return { items: rawItems.map(normalizeFeedItem), isMock: false };
}

export async function getNoticeById(noticeId: string): Promise<OfficialNoticeFeedItem> {
  const raw = await requestJson<Record<string, unknown>>(
    `/api/notices/${encodeURIComponent(noticeId)}`
  );
  return normalizeNoticeRecord(raw);
}

export async function analyzeNotice(
  file: File,
  sourceUrl?: string,
  language = 'both'
): Promise<{ data: NoticeAnalyzeResponse; isMock: boolean }> {
  if (isMockModeEnabled()) {
    await new Promise((r) => setTimeout(r, 500));
    return { data: buildMockNoticeExtraction(file, sourceUrl), isMock: true };
  }

  // Do NOT set Content-Type manually; browser sets multipart/form-data boundary
  const formData = new FormData();
  formData.append('file', file);
  formData.append('language', language);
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
  adminTokenOrRole = 'demo-admin'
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

  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  };
  if (adminTokenOrRole === 'demo-admin') {
    headers['X-Admin-Role'] = 'demo-admin';
  } else if (adminTokenOrRole.trim()) {
    headers['X-Demo-Admin-Token'] = adminTokenOrRole.trim();
  }

  const raw = await requestJson<Record<string, unknown>>('/api/notices/publish', {
    method: 'POST',
    headers,
    body: JSON.stringify(payload),
  });

  const itemObj = (raw.item && typeof raw.item === 'object' ? raw.item : raw) as Record<
    string,
    unknown
  >;
  const normalized =
    'recordType' in itemObj || 'postType' in itemObj
      ? (normalizeFeedItem(itemObj) as OfficialNoticeFeedItem)
      : normalizeNoticeRecord(itemObj);
  return { item: normalized, isMock: false };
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

  const raw = await requestJson<Record<string, unknown>>(
    '/api/issues',
    {
      method: 'POST',
      body: formData,
    }
  );

  if (raw.item && typeof raw.item === 'object') {
    return {
      item: normalizeFeedItem(raw.item as Record<string, unknown>) as CitizenIssueFeedItem,
      isMock: false,
    };
  }
  const rep = (raw.report && typeof raw.report === 'object' ? raw.report : raw) as Record<
    string,
    unknown
  >;
  const rawCategory = String(rep.category || payload.category || 'other') as IssueCategory;
  return {
    item: {
      id: String(rep.id || ''),
      recordType: 'citizen_issue_report',
      createdAt: String(rep.createdAt || new Date().toISOString()),
      status: String(rep.status || 'awaiting_review'),
      category: ALLOWED_ISSUE_CATEGORIES.has(rawCategory) ? rawCategory : 'other',
      description: String(rep.description || payload.description),
      aiSummary: rep.summary ? String(rep.summary) : payload.aiSummary || null,
      location: String(rep.locationText || payload.location),
      ward: rep.ward ? String(rep.ward) : payload.ward || null,
      photoUrl: null,
      citizenLabel: 'Citizen-submitted · Awaiting review',
    },
    isMock: false,
  };
}

export interface PendingIssueReport {
  id: string;
  category: IssueCategory;
  summary: string;
  description: string;
  ward?: string | null;
  landmark?: string | null;
  locationText?: string | null;
  hasImage: boolean;
  status: string;
  rejectionReason?: string | null;
  moderatedAt?: string | null;
  createdAt: string;
}

export type ModerationStatusFilter = 'all' | 'awaiting_review' | 'approved' | 'rejected';

export interface IssueModerationStats {
  pending: number;
  approved: number;
  rejected: number;
  total: number;
}

export interface ModerationListResponse {
  items: PendingIssueReport[];
  stats: IssueModerationStats;
}

export async function getPendingIssues(adminToken: string): Promise<PendingIssueReport[]> {
  if (isMockModeEnabled()) {
    return [];
  }
  return requestJson<PendingIssueReport[]>('/api/issues/pending', {
    headers: {
      'X-Demo-Admin-Token': adminToken.trim(),
    },
  });
}

export async function getModerationIssues(
  adminToken: string,
  status: ModerationStatusFilter = 'all'
): Promise<ModerationListResponse> {
  if (isMockModeEnabled()) {
    return {
      items: [],
      stats: { pending: 0, approved: 0, rejected: 0, total: 0 },
    };
  }
  const params = new URLSearchParams({ status });
  return requestJson<ModerationListResponse>(`/api/issues/moderation?${params.toString()}`, {
    headers: {
      'X-Demo-Admin-Token': adminToken.trim(),
    },
  });
}

export async function moderateIssue(
  issueId: string,
  action: 'approve' | 'reject',
  adminToken: string,
  reason?: string
): Promise<{ report: PendingIssueReport }> {
  const payload: { action: 'approve' | 'reject'; reason?: string } = { action };
  if (action === 'reject' && reason && reason.trim()) {
    payload.reason = reason.trim();
  }
  const res = await requestJson<{ report: PendingIssueReport }>(
    `/api/issues/${encodeURIComponent(issueId)}/moderate`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Demo-Admin-Token': adminToken.trim(),
      },
      body: JSON.stringify(payload),
    }
  );
  return { report: res.report };
}

export async function fetchProtectedIssueImage(
  issueId: string,
  adminToken: string,
  signal?: AbortSignal
): Promise<string> {
  let response: Response;
  try {
    response = await fetch(
      `${API_BASE_URL}/api/issues/${encodeURIComponent(issueId)}/image`,
      {
        headers: {
          'X-Demo-Admin-Token': adminToken.trim(),
        },
        signal,
      }
    );
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw err;
    }
    throw new ApiError('Unable to load issue photograph from backend.', undefined, true);
  }
  if (!response.ok) {
    const message = await parseErrorMessage(response);
    throw new ApiError(message, response.status, false);
  }
  const blob = await response.blob();
  return URL.createObjectURL(blob);
}
