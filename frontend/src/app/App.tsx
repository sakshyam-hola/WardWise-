import { useState } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppLayout } from '../components/layout/AppLayout';
import { AdminModerationPage } from '../features/admin/AdminModerationPage';
import { CommunityFeedPage } from '../features/feed/CommunityFeedPage';
import { ReportIssuePage } from '../features/issues/ReportIssuePage';
import { NoticeDetailsPage } from '../features/notices/NoticeDetailsPage';
import { NoticeImportPage } from '../features/notices/NoticeImportPage';
import { NoticesListPage } from '../features/notices/NoticesListPage';
import { isMockModeEnabled } from '../services/api';

export function App() {
  const [mockMode, setMockMode] = useState<boolean>(() => isMockModeEnabled());

  const syncMockMode = () => {
    setMockMode(isMockModeEnabled());
  };

  return (
    <BrowserRouter>
      <AppLayout mockMode={mockMode} onToggleMockMode={syncMockMode}>
        <Routes>
          <Route
            path="/"
            element={<CommunityFeedPage mockMode={mockMode} onSyncMockMode={syncMockMode} />}
          />
          <Route
            path="/notices"
            element={<NoticesListPage mockMode={mockMode} onSyncMockMode={syncMockMode} />}
          />
          <Route
            path="/notices/:id"
            element={<NoticeDetailsPage mockMode={mockMode} onSyncMockMode={syncMockMode} />}
          />
          <Route path="/report" element={<ReportIssuePage />} />
          <Route path="/admin/import" element={<NoticeImportPage />} />
          <Route path="/admin/moderation" element={<AdminModerationPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AppLayout>
    </BrowserRouter>
  );
}

export default App;
