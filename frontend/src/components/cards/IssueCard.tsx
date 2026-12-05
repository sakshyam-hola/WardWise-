import { ISSUE_CATEGORY_LABELS, type CitizenIssueFeedItem } from '../../types/wardwise';

interface IssueCardProps {
  item: CitizenIssueFeedItem;
  onSelect?: (issue: CitizenIssueFeedItem) => void;
}

export function IssueCard({ item, onSelect }: IssueCardProps) {
  const categoryLabel = ISSUE_CATEGORY_LABELS[item.category] || item.category;
  const reportedDate = item.createdAt ? new Date(item.createdAt).toLocaleDateString() : 'Recent';

  return (
    <article
      className={`ww-card ww-card-issue${onSelect ? ' ww-card-interactive' : ''}`}
      onClick={onSelect ? () => onSelect(item) : undefined}
      tabIndex={onSelect ? 0 : undefined}
      onKeyDown={
        onSelect
          ? (e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                onSelect(item);
              }
            }
          : undefined
      }
    >
      <div className="ww-badge-row">
        <span className="ww-badge ww-badge-teal">Citizen-Submitted Report</span>
        <span className="ww-badge ww-badge-amber">Status: {item.status || 'awaiting_review'}</span>
        <span className="ww-badge ww-badge-slate">{categoryLabel}</span>
      </div>

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '1rem', alignItems: 'flex-start' }}>
        <div style={{ flex: '1 1 280px' }}>
          <p style={{ margin: '0 0 0.45rem', fontSize: '0.86rem', color: 'var(--text-secondary)' }}>
            <strong>Location:</strong> {item.location}
            {item.ward ? ` (${item.ward})` : ''} · <strong>Reported:</strong> {reportedDate}
          </p>

          <p style={{ margin: '0 0 0.6rem', color: 'var(--text-primary)' }}>{item.description}</p>

          {item.aiSummary ? (
            <div
              style={{
                backgroundColor: 'var(--bg-page)',
                padding: '0.55rem 0.75rem',
                borderRadius: 'var(--radius-sm)',
                fontSize: '0.86rem',
                color: 'var(--text-secondary)',
              }}
            >
              <strong>AI-Generated Neutral Summary:</strong> {item.aiSummary}
            </div>
          ) : null}
        </div>

        {item.photoUrl ? (
          <img
            src={item.photoUrl}
            alt={`Citizen report at ${item.location}`}
            className="ww-photo-preview"
            style={{ width: '160px', height: '115px' }}
          />
        ) : item.hasImage ? (
          <div
            style={{
              padding: '0.5rem 0.75rem',
              backgroundColor: 'var(--bg-page)',
              border: '1px solid var(--border-color)',
              borderRadius: 'var(--radius-sm)',
              fontSize: '0.82rem',
              color: 'var(--text-secondary)',
            }}
          >
            Photo attached (stored privately in restricted backend storage)
          </div>
        ) : null}
      </div>

      {onSelect ? (
        <div
          style={{
            marginTop: '0.75rem',
            paddingTop: '0.6rem',
            borderTop: '1px solid var(--border-color)',
            display: 'flex',
            justifyContent: 'flex-end',
          }}
        >
          <button
            type="button"
            className="ww-btn ww-btn-secondary ww-btn-sm"
            onClick={(e) => {
              e.stopPropagation();
              onSelect(item);
            }}
          >
            View Report Details
          </button>
        </div>
      ) : null}
    </article>
  );
}
