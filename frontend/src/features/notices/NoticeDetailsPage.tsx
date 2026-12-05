import { useEffect, useState } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import { StatusBanner } from '../../components/common/StatusBanner';
import { ApiError, getNoticeById, setMockModeOverride } from '../../services/api';
import type { OfficialNoticeFeedItem } from '../../types/wardwise';
import { NoticeQaPanel } from '../questions/NoticeQaPanel';

interface NoticeDetailsPageProps {
  mockMode: boolean;
  onSyncMockMode: () => void;
}

export function NoticeDetailsPage({ mockMode, onSyncMockMode }: NoticeDetailsPageProps) {
  const { id } = useParams<{ id: string }>();
  const location = useLocation();
  const stateNotice = (location.state as { notice?: OfficialNoticeFeedItem } | null)?.notice;

  const [notice, setNotice] = useState<OfficialNoticeFeedItem | null>(stateNotice ?? null);
  const [loadingNotice, setLoadingNotice] = useState<boolean>(!stateNotice);
  const [noticeError, setNoticeError] = useState<{ message: string; isNetwork: boolean } | null>(
    null
  );

  useEffect(() => {
    if (stateNotice || !id) return;
    let active = true;

    async function fetchNotice() {
      if (!id) return;
      try {
        const res = await getNoticeById(id);
        if (!active) return;
        if (!res.item) {
          setNoticeError({ message: 'Notice not found.', isNetwork: false });
        } else {
          setNotice(res.item);
          setNoticeError(null);
        }
      } catch (err) {
        if (!active) return;
        if (err instanceof ApiError) {
          setNoticeError({ message: err.message, isNetwork: err.isNetworkError });
        } else {
          setNoticeError({ message: 'Unable to load notice details.', isNetwork: false });
        }
      } finally {
        if (active) setLoadingNotice(false);
      }
    }

    void fetchNotice();
    return () => {
      active = false;
    };
  }, [id, stateNotice, mockMode]);

  if (loadingNotice) {
    return (
      <div className="ww-card" aria-busy="true">
        Loading notice details...
      </div>
    );
  }

  if (noticeError || !notice) {
    return (
      <div className="ww-stack">
        <StatusBanner
          variant="error"
          title="Error"
          message={noticeError?.message || 'Notice not found.'}
          actionLabel={noticeError?.isNetwork ? 'Enable Demo / Mock Mode' : undefined}
          onAction={
            noticeError?.isNetwork
              ? () => {
                  setMockModeOverride(true);
                  onSyncMockMode();
                }
              : undefined
          }
        />
        <div>
          <Link to="/notices" className="ww-btn ww-btn-secondary" style={{ textDecoration: 'none' }}>
            Back to Notices
          </Link>
        </div>
      </div>
    );
  }

  const { extraction } = notice;

  return (
    <div className="ww-stack">
      <div>
        <Link to="/notices" style={{ fontSize: '0.9rem' }}>
          ← Back to Public Notices
        </Link>
      </div>

      <article className="ww-card ww-card-notice">
        <div className="ww-badge-row">
          <span className="ww-badge ww-badge-navy">Official Source Notice</span>
          <span className="ww-badge ww-badge-teal">
            {notice.aiSummaryLabel || 'AI-Generated Summary'}
          </span>
          {extraction.noticeType ? (
            <span className="ww-badge ww-badge-slate">{extraction.noticeType}</span>
          ) : null}
        </div>

        <h1 className="ww-page-title" style={{ marginBottom: '0.5rem' }}>
          {extraction.title || extraction.projectName || 'Public Notice'}
        </h1>

        <p style={{ margin: '0 0 1rem', color: 'var(--text-secondary)' }}>
          <strong>Original Document / Source:</strong>{' '}
          {notice.sourceUrl ? (
            <a href={notice.sourceUrl} target="_blank" rel="noreferrer">
              {notice.sourceUrl}
            </a>
          ) : (
            <span>Not provided</span>
          )}
        </p>

        <div className="ww-meta-grid" style={{ marginBottom: '1.15rem' }}>
          <div>
            <div className="ww-meta-item-label">Issuing Authority</div>
            <div className="ww-meta-item-value">
              {extraction.issuingAuthority || 'Not specified'}
            </div>
          </div>
          <div>
            <div className="ww-meta-item-label">Publication Date</div>
            <div className="ww-meta-item-value">
              {extraction.publishedDate || 'Not specified'}
            </div>
          </div>
          <div>
            <div className="ww-meta-item-label">Deadline</div>
            <div className="ww-meta-item-value">{extraction.deadline || 'Not specified'}</div>
          </div>
          <div>
            <div className="ww-meta-item-label">Project Name</div>
            <div className="ww-meta-item-value">{extraction.projectName || 'Not specified'}</div>
          </div>
          <div>
            <div className="ww-meta-item-label">Location</div>
            <div className="ww-meta-item-value">{extraction.location || 'Not specified'}</div>
          </div>
          <div>
            <div className="ww-meta-item-label">Budget</div>
            <div className="ww-meta-item-value">{extraction.budgetText || 'Not specified'}</div>
          </div>
          {extraction.tenderReference ? (
            <div>
              <div className="ww-meta-item-label">Tender Reference</div>
              <div className="ww-meta-item-value">{extraction.tenderReference}</div>
            </div>
          ) : null}
          {extraction.sourcePages.length > 0 ? (
            <div>
              <div className="ww-meta-item-label">Source Pages</div>
              <div className="ww-meta-item-value">{extraction.sourcePages.join(', ')}</div>
            </div>
          ) : null}
        </div>

        <div className="ww-grid-2" style={{ marginBottom: '1rem' }}>
          <div className="ww-card" style={{ backgroundColor: 'var(--bg-page)' }}>
            <h2 style={{ margin: '0 0 0.45rem', fontSize: '1rem', color: 'var(--navy-900)' }}>
              English Summary
            </h2>
            <p style={{ margin: 0 }}>
              {extraction.summaryEn || 'No English summary was provided for this notice.'}
            </p>
          </div>

          <div className="ww-card" style={{ backgroundColor: 'var(--bg-page)' }}>
            <h2 style={{ margin: '0 0 0.45rem', fontSize: '1rem', color: 'var(--navy-900)' }}>
              नेपाली सारांश (Nepali Summary)
            </h2>
            <p style={{ margin: 0 }}>
              {extraction.summaryNe || 'नेपाली सारांश उपलब्ध छैन।'}
            </p>
          </div>
        </div>

        {extraction.keyPoints.length > 0 ? (
          <div style={{ marginBottom: '1rem' }}>
            <h2 style={{ margin: '0 0 0.45rem', fontSize: '1rem', color: 'var(--navy-900)' }}>
              Key Points
            </h2>
            <ul style={{ margin: 0, paddingLeft: '1.25rem' }}>
              {extraction.keyPoints.map((point, idx) => (
                <li key={idx} style={{ marginBottom: '0.25rem' }}>
                  {point}
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {extraction.uncertainties.length > 0 || extraction.missingFields.length > 0 ? (
          <div className="ww-alert ww-alert-warning">
            {extraction.uncertainties.length > 0 ? (
              <div style={{ marginBottom: '0.35rem' }}>
                <strong>Flagged Uncertainties:</strong> {extraction.uncertainties.join(' · ')}
              </div>
            ) : null}
            {extraction.missingFields.length > 0 ? (
              <div>
                <strong>Fields Not Specified in Source:</strong>{' '}
                {extraction.missingFields.join(', ')}
              </div>
            ) : null}
          </div>
        ) : null}
      </article>

      <NoticeQaPanel noticeId={notice.id} onSyncMockMode={onSyncMockMode} />
    </div>
  );
}
