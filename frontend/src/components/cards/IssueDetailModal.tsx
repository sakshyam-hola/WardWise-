import { useEffect } from 'react';
import { ISSUE_CATEGORY_LABELS, type CitizenIssueFeedItem } from '../../types/wardwise';

interface IssueDetailModalProps {
  issue: CitizenIssueFeedItem | null;
  onClose: () => void;
}

export function IssueDetailModal({ issue, onClose }: IssueDetailModalProps) {
  useEffect(() => {
    if (!issue) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [issue, onClose]);

  if (!issue) return null;

  const categoryLabel = ISSUE_CATEGORY_LABELS[issue.category] || issue.category;
  const reportedDate = issue.createdAt
    ? new Date(issue.createdAt).toLocaleString()
    : 'Recent';

  return (
    <div
      className="ww-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="issue-modal-title"
      onClick={onClose}
    >
      <div className="ww-modal" onClick={(e) => e.stopPropagation()}>
        <div className="ww-modal-header">
          <div>
            <div className="ww-badge-row">
              <span className="ww-badge ww-badge-teal">Citizen-Submitted Report</span>
              <span className="ww-badge ww-badge-amber">
                Status: {issue.status || 'awaiting_review'}
              </span>
              <span className="ww-badge ww-badge-slate">{categoryLabel}</span>
            </div>
            <h2 id="issue-modal-title" style={{ margin: 0, color: 'var(--navy-900)' }}>
              {categoryLabel} Issue — {issue.ward || issue.location}
            </h2>
          </div>

          <button
            type="button"
            className="ww-btn ww-btn-secondary ww-btn-sm"
            onClick={onClose}
            aria-label="Close issue details"
          >
            Close
          </button>
        </div>

        <div className="ww-meta-grid" style={{ marginBottom: '1rem' }}>
          <div>
            <div className="ww-meta-item-label">Ward</div>
            <div className="ww-meta-item-value">{issue.ward || 'Not specified separately'}</div>
          </div>
          <div>
            <div className="ww-meta-item-label">Landmark / Location</div>
            <div className="ww-meta-item-value">{issue.location}</div>
          </div>
          <div>
            <div className="ww-meta-item-label">Reported</div>
            <div className="ww-meta-item-value">{reportedDate}</div>
          </div>
          <div>
            <div className="ww-meta-item-label">Review Status</div>
            <div className="ww-meta-item-value">{issue.status || 'awaiting_review'}</div>
          </div>
        </div>

        <div style={{ marginBottom: '1rem' }}>
          <h3 style={{ margin: '0 0 0.35rem', fontSize: '0.95rem', color: 'var(--navy-900)' }}>
            Citizen Description
          </h3>
          <p style={{ margin: 0 }}>{issue.description}</p>
        </div>

        {issue.aiSummary ? (
          <div
            style={{
              backgroundColor: 'var(--bg-page)',
              border: '1px solid var(--border-color)',
              borderRadius: 'var(--radius-sm)',
              padding: '0.75rem',
              marginBottom: '1rem',
              fontSize: '0.9rem',
            }}
          >
            <strong>AI-Generated Neutral Summary:</strong> {issue.aiSummary}
          </div>
        ) : null}

        {issue.photoUrl ? (
          <div style={{ marginBottom: '1rem' }}>
            <div className="ww-label" style={{ marginBottom: '0.35rem' }}>
              Attached Photo
            </div>
            <img
              src={issue.photoUrl}
              alt={`Citizen report at ${issue.location}`}
              className="ww-photo-preview"
              style={{ maxHeight: '340px' }}
            />
          </div>
        ) : issue.hasImage ? (
          <div className="ww-alert ww-alert-info" style={{ marginBottom: '1rem' }}>
            A citizen photo was attached ({issue.imageRef || 'private reference'}) and is stored in
            restricted backend storage without public URL exposure.
          </div>
        ) : null}

        <div className="ww-alert ww-alert-info">
          This report is citizen-submitted and marked <code>{issue.status || 'awaiting_review'}</code>.
          WardWise does not claim official municipal verification or dispatch.
        </div>
      </div>
    </div>
  );
}
