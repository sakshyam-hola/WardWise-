import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { StatusBanner } from '../../components/common/StatusBanner';
import {
  ApiError,
  fetchProtectedIssueImage,
  getModerationIssues,
  isMockModeEnabled,
  moderateIssue,
  type IssueModerationStats,
  type ModerationStatusFilter,
  type PendingIssueReport,
} from '../../services/api';

function ProtectedIssuePhoto({ issueId, adminToken }: { issueId: string; adminToken: string }) {
  const requestKey = `${issueId}:${adminToken}`;
  const [photoState, setPhotoState] = useState<{
    key: string;
    url: string | null;
    error: string | null;
  }>({ key: '', url: null, error: null });

  useEffect(() => {
    const controller = new AbortController();
    let createdUrl: string | null = null;

    fetchProtectedIssueImage(issueId, adminToken, controller.signal)
      .then((url) => {
        createdUrl = url;
        setPhotoState({ key: requestKey, url, error: null });
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') {
          return;
        }
        setPhotoState({
          key: requestKey,
          url: null,
          error: err instanceof ApiError ? err.message : 'Unable to load photograph.',
        });
      });

    return () => {
      controller.abort();
      if (createdUrl) {
        URL.revokeObjectURL(createdUrl);
      }
    };
  }, [issueId, adminToken, requestKey]);

  const isCurrent = photoState.key === requestKey;
  if (!isCurrent) {
    return <p className="ww-muted">Loading photograph...</p>;
  }
  if (photoState.error) {
    return <p className="ww-muted">{photoState.error}</p>;
  }
  if (!photoState.url) {
    return <p className="ww-muted">Loading photograph...</p>;
  }
  return (
    <img
      src={photoState.url}
      alt={`Citizen report ${issueId}`}
      style={{
        maxWidth: '100%',
        maxHeight: '240px',
        borderRadius: '8px',
        objectFit: 'contain',
        border: '1px solid var(--ww-border, #e2e8f0)',
      }}
    />
  );
}

const INITIAL_STATS: IssueModerationStats = {
  pending: 0,
  approved: 0,
  rejected: 0,
  total: 0,
};

export function AdminModerationPage() {
  const [tokenInput, setTokenInput] = useState('');
  const [adminToken, setAdminToken] = useState('');
  const [statusFilter, setStatusFilter] = useState<ModerationStatusFilter>('awaiting_review');
  const [items, setItems] = useState<PendingIssueReport[]>([]);
  const [stats, setStats] = useState<IssueModerationStats>(INITIAL_STATS);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const [pendingAction, setPendingAction] = useState<{
    issue: PendingIssueReport;
    action: 'approve' | 'reject';
  } | null>(null);
  const [rejectReason, setRejectReason] = useState('');
  const [submittingAction, setSubmittingAction] = useState(false);

  const loadModerationData = useCallback(
    async (token: string, filter: ModerationStatusFilter) => {
      setLoading(true);
      setError(null);
      try {
        const res = await getModerationIssues(token, filter);
        setItems(res.items);
        setStats(res.stats);
        return true;
      } catch (err) {
        setError(
          err instanceof ApiError
            ? err.message
            : 'Failed to load moderation queue. Verify your administrator token.'
        );
        return false;
      } finally {
        setLoading(false);
      }
    },
    []
  );

  const handleFilterChange = (nextFilter: ModerationStatusFilter) => {
    setStatusFilter(nextFilter);
    if (adminToken) {
      void loadModerationData(adminToken, nextFilter);
    }
  };

  const handleSignIn = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = tokenInput.trim();
    if (!trimmed) {
      setError('Please enter the configured administrator token.');
      return;
    }
    setFeedback(null);
    const ok = await loadModerationData(trimmed, statusFilter);
    if (ok) {
      setAdminToken(trimmed);
      setTokenInput('');
    }
  };

  const handleSignOut = () => {
    setAdminToken('');
    setTokenInput('');
    setItems([]);
    setStats(INITIAL_STATS);
    setPendingAction(null);
    setRejectReason('');
    setError(null);
    setFeedback(null);
  };

  const handleConfirmModeration = async () => {
    if (!pendingAction || !adminToken) return;
    const { issue, action } = pendingAction;
    if (action === 'reject' && !rejectReason.trim()) {
      setError('Please provide a reason before rejecting this report.');
      return;
    }

    setSubmittingAction(true);
    setError(null);
    setFeedback(null);
    try {
      const res = await moderateIssue(issue.id, action, adminToken, rejectReason);
      setFeedback(
        action === 'approve'
          ? `Report ${res.report.id} approved and published to the Community Feed.`
          : `Report ${res.report.id} rejected and kept hidden from the public feed.`
      );
      setPendingAction(null);
      setRejectReason('');
      await loadModerationData(adminToken, statusFilter);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Moderation action failed.');
    } finally {
      setSubmittingAction(false);
    }
  };

  return (
    <section className="ww-page">
      <div className="ww-page-header">
        <div>
          <h1>Admin Moderation Dashboard</h1>
          <p className="ww-muted">
            Review citizen-submitted issue reports before they appear on the public Community Feed.
          </p>
        </div>
        {adminToken && (
          <button type="button" className="ww-btn ww-btn-secondary" onClick={handleSignOut}>
            Sign Out
          </button>
        )}
      </div>

      {isMockModeEnabled() && (
        <StatusBanner
          variant="warning"
          title="Demo / Mock Mode is active"
          message="Switch to Live Backend mode in the top bar to review and moderate real citizen reports."
        />
      )}

      {error && <StatusBanner variant="error" title="Moderation error" message={error} />}
      {feedback && <StatusBanner variant="success" title="Moderation updated" message={feedback} />}

      {!adminToken ? (
        <form className="ww-card ww-form" onSubmit={handleSignIn} style={{ maxWidth: '480px' }}>
          <h2>Administrator Sign In</h2>
          <p className="ww-muted">
            Enter your configured demo-admin token. The token is kept in memory only for this view.
          </p>
          <label className="ww-field">
            <span className="ww-label">Administrator Token</span>
            <input
              type="password"
              className="ww-input"
              value={tokenInput}
              onChange={(e) => setTokenInput(e.target.value)}
              placeholder="Enter administrator token"
              autoComplete="off"
              required
            />
          </label>
          <div className="ww-actions">
            <button type="submit" className="ww-btn ww-btn-primary" disabled={loading}>
              {loading ? 'Verifying...' : 'Sign In'}
            </button>
          </div>
        </form>
      ) : (
        <>
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))',
              gap: '12px',
              marginBottom: '16px',
            }}
          >
            <div className="ww-card">
              <div className="ww-muted">Pending Review</div>
              <strong style={{ fontSize: '1.5rem' }}>{stats.pending}</strong>
            </div>
            <div className="ww-card">
              <div className="ww-muted">Approved</div>
              <strong style={{ fontSize: '1.5rem' }}>{stats.approved}</strong>
            </div>
            <div className="ww-card">
              <div className="ww-muted">Rejected</div>
              <strong style={{ fontSize: '1.5rem' }}>{stats.rejected}</strong>
            </div>
            <div className="ww-card">
              <div className="ww-muted">Total Reports</div>
              <strong style={{ fontSize: '1.5rem' }}>{stats.total}</strong>
            </div>
          </div>

          <div className="ww-actions" style={{ marginBottom: '16px', flexWrap: 'wrap' }}>
            {(
              [
                ['awaiting_review', `Pending (${stats.pending})`],
                ['approved', `Approved (${stats.approved})`],
                ['rejected', `Rejected (${stats.rejected})`],
                ['all', `All (${stats.total})`],
              ] as Array<[ModerationStatusFilter, string]>
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                className={`ww-btn ${statusFilter === key ? 'ww-btn-primary' : 'ww-btn-secondary'}`}
                onClick={() => handleFilterChange(key)}
              >
                {label}
              </button>
            ))}
          </div>

          {pendingAction && (
            <div
              className="ww-card"
              role="dialog"
              aria-modal="true"
              aria-label="Confirm moderation decision"
              style={{ marginBottom: '16px', borderColor: 'var(--ww-primary, #1d4ed8)' }}
            >
              <h3>
                {pendingAction.action === 'approve'
                  ? `Approve report ${pendingAction.issue.id}?`
                  : `Reject report ${pendingAction.issue.id}?`}
              </h3>
              <p className="ww-muted">{pendingAction.issue.summary}</p>
              {pendingAction.action === 'reject' && (
                <label className="ww-field" style={{ marginTop: '8px' }}>
                  <span className="ww-label">Rejection Reason</span>
                  <textarea
                    className="ww-input"
                    rows={3}
                    value={rejectReason}
                    onChange={(e) => setRejectReason(e.target.value)}
                    placeholder="Provide a clear reason for rejecting this report..."
                    required
                  />
                </label>
              )}
              <div className="ww-actions" style={{ marginTop: '12px' }}>
                <button
                  type="button"
                  className="ww-btn ww-btn-primary"
                  disabled={submittingAction}
                  onClick={handleConfirmModeration}
                >
                  {submittingAction
                    ? 'Saving...'
                    : pendingAction.action === 'approve'
                      ? 'Confirm Approve'
                      : 'Confirm Reject'}
                </button>
                <button
                  type="button"
                  className="ww-btn ww-btn-secondary"
                  disabled={submittingAction}
                  onClick={() => {
                    setPendingAction(null);
                    setRejectReason('');
                  }}
                >
                  Cancel
                </button>
              </div>
            </div>
          )}

          {loading ? (
            <div className="ww-card">Loading moderation reports...</div>
          ) : items.length === 0 ? (
            <div className="ww-card">
              <p className="ww-muted">No reports found in this moderation view.</p>
            </div>
          ) : (
            <div style={{ display: 'grid', gap: '16px' }}>
              {items.map((issue) => (
                <article key={issue.id} className="ww-card">
                  <div
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      gap: '12px',
                      flexWrap: 'wrap',
                      marginBottom: '8px',
                    }}
                  >
                    <div>
                      <strong>{issue.summary}</strong>
                      <div className="ww-muted" style={{ fontSize: '0.875rem' }}>
                        Ref: <code>{issue.id}</code> · Category: {issue.category} · Status:{' '}
                        <strong>{issue.status}</strong>
                      </div>
                    </div>
                    <div className="ww-muted" style={{ fontSize: '0.85rem' }}>
                      {new Date(issue.createdAt).toLocaleString()}
                    </div>
                  </div>

                  <p>{issue.description}</p>

                  <div className="ww-muted" style={{ fontSize: '0.875rem', marginBottom: '8px' }}>
                    {[issue.ward, issue.landmark, issue.locationText].filter(Boolean).join(' · ') ||
                      'No location metadata provided'}
                  </div>

                  {issue.rejectionReason && (
                    <p className="ww-muted" style={{ color: '#b91c1c' }}>
                      <strong>Rejection reason:</strong> {issue.rejectionReason}
                    </p>
                  )}

                  {issue.hasImage && (
                    <div style={{ marginTop: '10px', marginBottom: '12px' }}>
                      <ProtectedIssuePhoto issueId={issue.id} adminToken={adminToken} />
                    </div>
                  )}

                  {issue.status === 'awaiting_review' && (
                    <div className="ww-actions">
                      <button
                        type="button"
                        className="ww-btn ww-btn-primary"
                        onClick={() => {
                          setError(null);
                          setPendingAction({ issue, action: 'approve' });
                          setRejectReason('');
                        }}
                      >
                        Approve Report
                      </button>
                      <button
                        type="button"
                        className="ww-btn ww-btn-secondary"
                        onClick={() => {
                          setError(null);
                          setPendingAction({ issue, action: 'reject' });
                          setRejectReason('');
                        }}
                      >
                        Reject Report
                      </button>
                    </div>
                  )}
                </article>
              ))}
            </div>
          )}
        </>
      )}
    </section>
  );
}
