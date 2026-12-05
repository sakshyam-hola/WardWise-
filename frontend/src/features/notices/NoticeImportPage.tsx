import { useState, type ChangeEvent, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { StatusBanner } from '../../components/common/StatusBanner';
import { analyzeNotice, ApiError, publishNotice } from '../../services/api';
import type { NoticeExtraction, OfficialNoticeFeedItem } from '../../types/wardwise';

export function NoticeImportPage() {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [sourceUrl, setSourceUrl] = useState('');
  const [draftId, setDraftId] = useState<string | undefined>(undefined);
  const [extraction, setExtraction] = useState<NoticeExtraction | null>(null);
  const [keyPointsText, setKeyPointsText] = useState('');

  const [analyzing, setAnalyzing] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [analysisMock, setAnalysisMock] = useState(false);
  const [reviewConfirmed, setReviewConfirmed] = useState(false);
  const [publishedNotice, setPublishedNotice] = useState<OfficialNoticeFeedItem | null>(null);

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    setError(null);
    setPublishedNotice(null);
    const file = e.target.files?.[0] || null;
    if (file) {
      const lower = file.name.toLowerCase();
      const allowedExt = /\.(pdf|jpe?g|png|webp)$/.test(lower);
      const allowedMime =
        file.type === 'application/pdf' ||
        file.type === 'image/jpeg' ||
        file.type === 'image/png' ||
        file.type === 'image/webp';
      if (!allowedExt && !allowedMime) {
        setError('Please select a PDF or notice image (.pdf, .jpg, .png, .webp).');
        setSelectedFile(null);
        return;
      }
    }
    setSelectedFile(file);
  };

  const handleAnalyze = async () => {
    if (!selectedFile) {
      setError('Please upload a public notice PDF before analyzing.');
      return;
    }

    setAnalyzing(true);
    setError(null);
    setPublishedNotice(null);

    try {
      const res = await analyzeNotice(selectedFile, sourceUrl);
      setDraftId(res.data.draftId);
      setExtraction(res.data.extraction);
      setKeyPointsText(res.data.extraction.keyPoints.join('\n'));
      setAnalysisMock(res.isMock);
      setReviewConfirmed(false);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Failed to analyze the notice PDF.'
      );
    } finally {
      setAnalyzing(false);
    }
  };

  const updateField = <K extends keyof NoticeExtraction>(
    key: K,
    value: string
  ) => {
    setExtraction((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        [key]: value.trim() === '' ? null : value,
      };
    });
  };

  const handlePublish = async (e: FormEvent) => {
    e.preventDefault();
    if (!extraction) return;

    if (!extraction.title && !extraction.projectName) {
      setError('Please provide at least a Notice Title or Project Name before publishing.');
      return;
    }
    const trimmedUrl = sourceUrl.trim();
    if (!trimmedUrl || !/^https?:\/\/.+/i.test(trimmedUrl)) {
      setError('Please enter a valid Original Source URL starting with http:// or https://.');
      return;
    }
    if (!reviewConfirmed) {
      setError('Please confirm that you have reviewed the extracted fields before publishing.');
      return;
    }

    setPublishing(true);
    setError(null);

    const parsedKeyPoints = keyPointsText
      .split('\n')
      .map((line) => line.trim())
      .filter(Boolean);

    try {
      const res = await publishNotice({
        draftId,
        sourceUrl: sourceUrl.trim(),
        fileName: selectedFile?.name,
        extraction: {
          ...extraction,
          keyPoints: parsedKeyPoints,
        },
      });
      setPublishedNotice(res.item);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Failed to publish reviewed notice.'
      );
    } finally {
      setPublishing(false);
    }
  };

  const isMissing = (val: string | null | undefined, fieldName: string) =>
    !val || (extraction?.missingFields.includes(fieldName) ?? false);

  return (
    <div className="ww-stack">
      <div className="ww-page-header">
        <div>
          <h1 className="ww-page-title">Admin / Notice Import & Review</h1>
          <p className="ww-page-subtitle">
            Upload a public notice PDF, inspect Gemini-extracted fields, verify missing details,
            and publish a source-linked post.
          </p>
        </div>
      </div>

      <StatusBanner
        variant="info"
        title="Demo Admin Mode"
        message="This review workflow is for prototype demonstration. A demo admin is not an official government account."
      />

      {error ? <StatusBanner variant="error" title="Error" message={error} /> : null}

      {publishedNotice ? (
        <StatusBanner
          variant="success"
          title="Notice Published"
          message={`"${publishedNotice.extraction.title || publishedNotice.extraction.projectName || 'Notice'}" is now visible in the community feed.`}
        />
      ) : null}

      <section className="ww-card">
        <h2 style={{ margin: '0 0 0.85rem', fontSize: '1.1rem', color: 'var(--navy-900)' }}>
          1. Upload Notice PDF & Source Reference
        </h2>

        <div className="ww-grid-2">
          <div className="ww-field">
            <label htmlFor="notice-pdf" className="ww-label">
              Public Notice PDF or Image <span style={{ color: 'var(--red-700)' }}>*</span>
            </label>
            <input
              id="notice-pdf"
              type="file"
              accept="application/pdf,.pdf,image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp"
              className="ww-input"
              onChange={handleFileChange}
              disabled={analyzing || publishing}
            />
            <span className="ww-hint">
              Uploaded documents are treated as untrusted data; extracted fields always require
              human review.
            </span>
          </div>

          <div className="ww-field">
            <label htmlFor="notice-source-url" className="ww-label">
              Original Source URL <span style={{ color: 'var(--red-700)' }}>*</span>
            </label>
            <input
              id="notice-source-url"
              type="url"
              className="ww-input"
              placeholder="https://municipality.gov.np/notices/..."
              value={sourceUrl}
              onChange={(e) => setSourceUrl(e.target.value)}
              disabled={analyzing || publishing}
            />
            <span className="ww-hint">
              Preserved on the published feed card so residents can open the original source.
            </span>
          </div>
        </div>

        {selectedFile ? (
          <div
            className="ww-card"
            style={{
              backgroundColor: 'var(--bg-page)',
              padding: '0.85rem 1rem',
              marginBottom: '1rem',
            }}
          >
            <div style={{ fontSize: '0.88rem', fontWeight: 600, color: 'var(--navy-900)' }}>
              Selected File Preview
            </div>
            <div style={{ fontSize: '0.88rem', color: 'var(--text-secondary)', marginTop: '0.2rem' }}>
              <strong>Name:</strong> {selectedFile.name} · <strong>Size:</strong>{' '}
              {Math.max(1, Math.round(selectedFile.size / 1024))} KB · <strong>Type:</strong>{' '}
              {selectedFile.type || 'application/pdf'}
            </div>
          </div>
        ) : null}

        <button
          type="button"
          className="ww-btn ww-btn-primary"
          onClick={() => void handleAnalyze()}
          disabled={!selectedFile || analyzing || publishing}
        >
          {analyzing ? 'Analyzing PDF with Gemini...' : 'Analyze with Gemini'}
        </button>
      </section>

      {analyzing ? (
        <div className="ww-card" aria-busy="true">
          Extracting structured notice fields and bilingual summaries. Please wait...
        </div>
      ) : null}

      {extraction ? (
        <form onSubmit={handlePublish} className="ww-card">
          <div
            style={{
              display: 'flex',
              flexWrap: 'wrap',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: '0.75rem',
              marginBottom: '1rem',
            }}
          >
            <h2 style={{ margin: 0, fontSize: '1.1rem', color: 'var(--navy-900)' }}>
              2. Review & Edit Extracted Information
            </h2>
            <span className="ww-badge ww-badge-teal">
              {analysisMock ? 'Mock Extraction Preview' : 'Gemini Draft Extraction'}
            </span>
          </div>

          {extraction.missingFields.length > 0 || extraction.uncertainties.length > 0 ? (
            <div className="ww-alert ww-alert-warning" style={{ marginBottom: '1rem' }}>
              {extraction.missingFields.length > 0 ? (
                <div style={{ marginBottom: '0.3rem' }}>
                  <strong>Missing Information Indicators:</strong>{' '}
                  {extraction.missingFields.join(', ')} (kept empty rather than guessed).
                </div>
              ) : null}
              {extraction.uncertainties.length > 0 ? (
                <div>
                  <strong>Uncertainties:</strong> {extraction.uncertainties.join(' · ')}
                </div>
              ) : null}
            </div>
          ) : null}

          <div className="ww-grid-2">
            <div className="ww-field">
              <div className="ww-label-row">
                <label htmlFor="ext-title" className="ww-label">
                  Notice Title
                </label>
                {isMissing(extraction.title, 'title') ? (
                  <span className="ww-badge ww-badge-amber">Missing</span>
                ) : null}
              </div>
              <input
                id="ext-title"
                className={`ww-input${isMissing(extraction.title, 'title') ? ' ww-input-missing' : ''}`}
                value={extraction.title ?? ''}
                onChange={(e) => updateField('title', e.target.value)}
              />
            </div>

            <div className="ww-field">
              <div className="ww-label-row">
                <label htmlFor="ext-type" className="ww-label">
                  Notice Type
                </label>
                {isMissing(extraction.noticeType, 'noticeType') ? (
                  <span className="ww-badge ww-badge-amber">Missing</span>
                ) : null}
              </div>
              <input
                id="ext-type"
                className={`ww-input${isMissing(extraction.noticeType, 'noticeType') ? ' ww-input-missing' : ''}`}
                value={extraction.noticeType ?? ''}
                onChange={(e) => updateField('noticeType', e.target.value)}
                placeholder="e.g., tender, public_notice, budget_update"
              />
            </div>

            <div className="ww-field">
              <div className="ww-label-row">
                <label htmlFor="ext-authority" className="ww-label">
                  Issuing Authority
                </label>
                {isMissing(extraction.issuingAuthority, 'issuingAuthority') ? (
                  <span className="ww-badge ww-badge-amber">Missing</span>
                ) : null}
              </div>
              <input
                id="ext-authority"
                className={`ww-input${isMissing(extraction.issuingAuthority, 'issuingAuthority') ? ' ww-input-missing' : ''}`}
                value={extraction.issuingAuthority ?? ''}
                onChange={(e) => updateField('issuingAuthority', e.target.value)}
              />
            </div>

            <div className="ww-field">
              <div className="ww-label-row">
                <label htmlFor="ext-project" className="ww-label">
                  Project Name
                </label>
                {isMissing(extraction.projectName, 'projectName') ? (
                  <span className="ww-badge ww-badge-amber">Missing</span>
                ) : null}
              </div>
              <input
                id="ext-project"
                className={`ww-input${isMissing(extraction.projectName, 'projectName') ? ' ww-input-missing' : ''}`}
                value={extraction.projectName ?? ''}
                onChange={(e) => updateField('projectName', e.target.value)}
              />
            </div>

            <div className="ww-field">
              <div className="ww-label-row">
                <label htmlFor="ext-published" className="ww-label">
                  Published Date
                </label>
                {isMissing(extraction.publishedDate, 'publishedDate') ? (
                  <span className="ww-badge ww-badge-amber">Missing</span>
                ) : null}
              </div>
              <input
                id="ext-published"
                className={`ww-input${isMissing(extraction.publishedDate, 'publishedDate') ? ' ww-input-missing' : ''}`}
                value={extraction.publishedDate ?? ''}
                onChange={(e) => updateField('publishedDate', e.target.value)}
                placeholder="YYYY-MM-DD or leave empty if not in source"
              />
            </div>

            <div className="ww-field">
              <div className="ww-label-row">
                <label htmlFor="ext-deadline" className="ww-label">
                  Deadline
                </label>
                {isMissing(extraction.deadline, 'deadline') ? (
                  <span className="ww-badge ww-badge-amber">Missing</span>
                ) : null}
              </div>
              <input
                id="ext-deadline"
                className={`ww-input${isMissing(extraction.deadline, 'deadline') ? ' ww-input-missing' : ''}`}
                value={extraction.deadline ?? ''}
                onChange={(e) => updateField('deadline', e.target.value)}
                placeholder="YYYY-MM-DD or leave empty if not in source"
              />
            </div>

            <div className="ww-field">
              <div className="ww-label-row">
                <label htmlFor="ext-location" className="ww-label">
                  Location / Ward
                </label>
                {isMissing(extraction.location, 'location') ? (
                  <span className="ww-badge ww-badge-amber">Missing</span>
                ) : null}
              </div>
              <input
                id="ext-location"
                className={`ww-input${isMissing(extraction.location, 'location') ? ' ww-input-missing' : ''}`}
                value={extraction.location ?? ''}
                onChange={(e) => updateField('location', e.target.value)}
              />
            </div>

            <div className="ww-field">
              <div className="ww-label-row">
                <label htmlFor="ext-budget" className="ww-label">
                  Budget Text
                </label>
                {isMissing(extraction.budgetText, 'budgetText') ? (
                  <span className="ww-badge ww-badge-amber">Missing</span>
                ) : null}
              </div>
              <input
                id="ext-budget"
                className={`ww-input${isMissing(extraction.budgetText, 'budgetText') ? ' ww-input-missing' : ''}`}
                value={extraction.budgetText ?? ''}
                onChange={(e) => updateField('budgetText', e.target.value)}
              />
            </div>

            <div className="ww-field">
              <div className="ww-label-row">
                <label htmlFor="ext-tender-ref" className="ww-label">
                  Tender Reference
                </label>
                {isMissing(extraction.tenderReference, 'tenderReference') ? (
                  <span className="ww-badge ww-badge-amber">Missing</span>
                ) : null}
              </div>
              <input
                id="ext-tender-ref"
                className={`ww-input${isMissing(extraction.tenderReference, 'tenderReference') ? ' ww-input-missing' : ''}`}
                value={extraction.tenderReference ?? ''}
                onChange={(e) => updateField('tenderReference', e.target.value)}
              />
            </div>

            <div className="ww-field">
              <label className="ww-label">Original Source Information</label>
              <div
                style={{
                  padding: '0.55rem 0.75rem',
                  backgroundColor: 'var(--bg-page)',
                  border: '1px solid var(--border-color)',
                  borderRadius: 'var(--radius-sm)',
                  fontSize: '0.88rem',
                }}
              >
                <div>
                  <strong>File:</strong> {selectedFile?.name || 'Uploaded PDF'}
                </div>
                <div>
                  <strong>Pages:</strong>{' '}
                  {extraction.sourcePages.length > 0
                    ? extraction.sourcePages.join(', ')
                    : 'Not specified'}
                </div>
                <div>
                  <strong>URL:</strong> {sourceUrl || 'Enter source URL above before publishing'}
                </div>
              </div>
            </div>
          </div>

          <div className="ww-field">
            <label htmlFor="ext-summary-en" className="ww-label">
              English Summary
            </label>
            <textarea
              id="ext-summary-en"
              className="ww-textarea"
              rows={3}
              value={extraction.summaryEn ?? ''}
              onChange={(e) => updateField('summaryEn', e.target.value)}
            />
          </div>

          <div className="ww-field">
            <label htmlFor="ext-summary-ne" className="ww-label">
              Nepali Summary (नेपाली सारांश)
            </label>
            <textarea
              id="ext-summary-ne"
              className="ww-textarea"
              rows={3}
              value={extraction.summaryNe ?? ''}
              onChange={(e) => updateField('summaryNe', e.target.value)}
            />
          </div>

          <div className="ww-field">
            <label htmlFor="ext-keypoints" className="ww-label">
              Key Points (one per line)
            </label>
            <textarea
              id="ext-keypoints"
              className="ww-textarea"
              rows={4}
              value={keyPointsText}
              onChange={(e) => setKeyPointsText(e.target.value)}
            />
          </div>

          <div className="ww-field">
            <label
              style={{
                display: 'flex',
                alignItems: 'flex-start',
                gap: '0.55rem',
                cursor: 'pointer',
                fontSize: '0.92rem',
              }}
            >
              <input
                type="checkbox"
                checked={reviewConfirmed}
                onChange={(e) => setReviewConfirmed(e.target.checked)}
                disabled={publishing}
                style={{ marginTop: '0.2rem' }}
              />
              <span>
                I have reviewed these extracted fields against the original PDF and verified the
                source URL.
              </span>
            </label>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem', alignItems: 'center' }}>
            <button
              type="submit"
              className="ww-btn ww-btn-teal"
              disabled={publishing || !reviewConfirmed}
            >
              {publishing ? 'Publishing...' : 'Publish After Review'}
            </button>
            {publishedNotice ? (
              <>
                <Link
                  to={`/notices/${encodeURIComponent(publishedNotice.id)}`}
                  state={{ notice: publishedNotice }}
                  className="ww-btn ww-btn-secondary"
                  style={{ textDecoration: 'none' }}
                >
                  Open Published Notice
                </Link>
                <button
                  type="button"
                  className="ww-btn ww-btn-secondary"
                  onClick={() => {
                    setSelectedFile(null);
                    setSourceUrl('');
                    setDraftId(undefined);
                    setExtraction(null);
                    setKeyPointsText('');
                    setReviewConfirmed(false);
                    setPublishedNotice(null);
                    setError(null);
                  }}
                >
                  Import Another Notice
                </button>
              </>
            ) : null}
          </div>
        </form>
      ) : null}
    </div>
  );
}
