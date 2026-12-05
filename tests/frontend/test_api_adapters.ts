import assert from 'node:assert/strict';
import test from 'node:test';
import {
  adaptBackendFeedPost,
  adaptBackendNoticeRecord,
  normalizeFeedItem,
} from '../../frontend/src/services/api';

test('adaptBackendFeedPost maps official_source_notice using referenceId as notice id', () => {
  const mapped = adaptBackendFeedPost({
    id: 'post_abc123',
    postType: 'official_source_notice',
    referenceId: 'notice_xyz789',
    title: 'Ward 4 Drainage Upgrade Tender',
    summary: 'Invitation for bids for Ward 4 drainage.',
    summaryNe: 'वडा ४ ढल स्तरोन्नति सूचना।',
    category: 'tender',
    issuingAuthority: 'KMC Ward 4',
    sourceUrl: 'https://example.gov.np/notice.pdf',
    location: 'Ward 4, Kathmandu',
    status: 'published',
    isAiSummary: true,
    isVerifiedGovernment: false,
    createdAt: '2026-12-05T10:00:00+00:00',
    metadata: {
      noticeType: 'tender',
      publishedDate: '2026-12-01',
      deadline: '2026-12-20',
      projectName: 'Ward 4 Drainage Upgrade',
      budgetText: 'NPR 2,500,000',
      tenderReference: 'T-04-2083',
      keyPoints: ['Bid bond 2.5%'],
      missingFields: ['contactPhone'],
      uncertainties: ['Site visit date unclear'],
      sourcePages: [1, 2],
      fileName: 'ward4.pdf',
    },
  });

  if (mapped.recordType !== 'official_source_notice') {
    assert.fail('Expected official_source_notice');
  }
  assert.equal(mapped.id, 'notice_xyz789');
  assert.equal(mapped.sourceUrl, 'https://example.gov.np/notice.pdf');
  assert.equal(mapped.extraction.title, 'Ward 4 Drainage Upgrade Tender');
  assert.equal(mapped.extraction.deadline, '2026-12-20');
  assert.deepEqual(mapped.extraction.missingFields, ['contactPhone']);
  assert.deepEqual(mapped.extraction.uncertainties, ['Site visit date unclear']);
  assert.deepEqual(mapped.extraction.sourcePages, [1, 2]);
});

test('adaptBackendFeedPost maps citizen_issue_report and preserves imageRef without broken photoUrl', () => {
  const mapped = adaptBackendFeedPost({
    id: 'post_issue1',
    postType: 'citizen_issue_report',
    referenceId: 'issue_111',
    title: 'Pothole report (Ward 4)',
    summary: 'Deep pothole near chowk',
    summaryNe: null,
    category: 'pothole',
    issuingAuthority: null,
    sourceUrl: null,
    location: 'Ward 4, Main Chowk',
    status: 'awaiting_review',
    isAiSummary: false,
    isVerifiedGovernment: false,
    createdAt: '2026-12-05T10:05:00+00:00',
    metadata: {
      description: 'Large pothole near Ward 4 main chowk causing traffic hazard.',
      ward: 'Ward 4',
      hasImage: true,
      imageRef: 'img_deadbeef.png',
      disclaimer: 'Citizen-submitted prototype report awaiting review.',
    },
  });

  if (mapped.recordType !== 'citizen_issue_report') {
    assert.fail('Expected citizen_issue_report');
  }
  assert.equal(mapped.category, 'pothole');
  assert.equal(mapped.ward, 'Ward 4');
  assert.equal(mapped.photoUrl, null);
  assert.equal(mapped.hasImage, true);
  assert.equal(mapped.imageRef, 'img_deadbeef.png');
  assert.match(mapped.description, /main chowk/);
});

test('adaptBackendNoticeRecord converts NoticeRecord to OfficialNoticeFeedItem', () => {
  const mapped = adaptBackendNoticeRecord({
    id: 'notice_pub1',
    documentId: 'doc_1',
    fileName: 'notice.pdf',
    pageCount: 2,
    sourceUrl: 'https://example.gov.np/n.pdf',
    noticeType: 'public_notice',
    title: 'Water Supply Maintenance',
    issuingAuthority: 'Ward 2 Office',
    publishedDate: '2026-12-01',
    deadline: null,
    projectName: 'Pipeline Repair',
    location: 'Ward 2',
    budgetText: null,
    tenderReference: null,
    summaryEn: 'Temporary water supply interruption.',
    summaryNe: 'अस्थायी खानेपानी अवरोध।',
    keyPoints: ['Friday 8 AM - 2 PM'],
    missingFields: ['budgetText'],
    uncertainties: [],
    sourcePages: [1],
    isAiSummary: true,
    publishedAt: '2026-12-05T10:10:00+00:00',
  });

  assert.equal(mapped.recordType, 'official_source_notice');
  assert.equal(mapped.id, 'notice_pub1');
  assert.equal(mapped.extraction.summaryEn, 'Temporary water supply interruption.');
  assert.deepEqual(mapped.extraction.missingFields, ['budgetText']);
});

test('normalizeFeedItem handles both BackendFeedPost and direct FeedItem', () => {
  const direct = normalizeFeedItem({
    id: 'demo-1',
    recordType: 'citizen_issue_report',
    createdAt: '2026-12-05T10:00:00Z',
    status: 'awaiting_review',
    category: 'drainage',
    description: 'Blocked drain',
    aiSummary: 'Blocked drain',
    location: 'Ward 1',
    ward: 'Ward 1',
    photoUrl: null,
    citizenLabel: 'Citizen-submitted · Awaiting review',
  });
  if (direct.recordType !== 'citizen_issue_report') {
    assert.fail('Expected citizen_issue_report');
  }
  assert.equal(direct.hasImage, false);
});
