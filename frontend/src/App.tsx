import { useCallback, useEffect, useState } from 'react';
import { BarChart3, FolderKanban, ScanSearch, FileCheck2, X } from 'lucide-react';
import type {
  DashboardMetrics,
  DocStatus,
  DocumentDetail,
  DocumentSummary,
  HealthResponse,
  LineItem,
} from './types';
import {
  deleteDocument,
  fetchDocument,
  fetchDocuments,
  fetchHealth,
  fetchMetrics,
  loadDemoPack,
  resolveDuplicate,
  updateDocumentFields,
  updateDocumentStatus,
  uploadDocuments,
} from './api';
import { DashboardView } from './components/DashboardView';
import { UploadQueueView } from './components/UploadQueueView';
import { ReviewWorkspace } from './components/ReviewWorkspace';

type ActiveTab = 'dashboard' | 'queue' | 'review';

export default function App() {
  const [tab, setTab] = useState<ActiveTab>('dashboard');
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [selectedDoc, setSelectedDoc] = useState<DocumentDetail | null>(null);

  const [statusFilter, setStatusFilter] = useState('ALL');
  const [typeFilter, setTypeFilter] = useState('ALL');
  const [searchQuery, setSearchQuery] = useState('');

  const [busyDemo, setBusyDemo] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [banner, setBanner] = useState<{ kind: 'info' | 'success' | 'error'; text: string } | null>(null);

  const refreshData = useCallback(async () => {
    try {
      const [h, m, docs] = await Promise.all([
        fetchHealth(),
        fetchMetrics(),
        fetchDocuments({ status: statusFilter, doc_type: typeFilter, search: searchQuery }),
      ]);
      setHealth(h);
      setMetrics(m);
      setDocuments(docs);
    } catch (err) {
      setBanner({
        kind: 'error',
        text: err instanceof Error ? err.message : 'Unable to reach IDP backend API.',
      });
    }
  }, [statusFilter, typeFilter, searchQuery]);

  useEffect(() => {
    void refreshData();
  }, [refreshData]);

  const handleOpenDoc = async (id: number) => {
    try {
      const detail = await fetchDocument(id);
      setSelectedDoc(detail);
      setTab('review');
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Failed to load document.' });
    }
  };

  const handleLoadDemo = async (reset = false) => {
    setBusyDemo(true);
    setBanner(null);
    try {
      const res = await loadDemoPack(reset);
      setBanner({
        kind: 'success',
        text: `Loaded ${res.uploaded_count} demo document(s) — including clean GST invoice, skewed OpenCV scan, tampered error invoice, PO match & fuzzy duplicate.`,
      });
      await refreshData();
      setTab('queue');
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Demo pack failed to load.' });
    } finally {
      setBusyDemo(false);
    }
  };

  const handleUploadFiles = async (files: File[]) => {
    setUploading(true);
    setBanner(null);
    try {
      const res = await uploadDocuments(files);
      const errSuffix = res.errors.length ? ` (${res.errors.length} failed)` : '';
      setBanner({
        kind: res.errors.length ? 'info' : 'success',
        text: `Processed ${res.uploaded_count} document(s)${errSuffix}.`,
      });
      await refreshData();
      if (res.documents.length === 1) {
        setSelectedDoc(res.documents[0]);
        setTab('review');
      }
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Upload failed.' });
    } finally {
      setUploading(false);
    }
  };

  const handleSaveFields = async (payload: Partial<DocumentDetail> & { line_items?: LineItem[] }) => {
    if (!selectedDoc) return;
    setSaving(true);
    try {
      const updated = await updateDocumentFields(selectedDoc.id, { ...payload, actor: 'reviewer' });
      setSelectedDoc(updated);
      setBanner({
        kind: 'success',
        text: `Saved & re-validated (${updated.pass_count} Pass, ${updated.warning_count} Warn, ${updated.fail_count} Fail).`,
      });
      await refreshData();
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Save failed.' });
    } finally {
      setSaving(false);
    }
  };

  const handleChangeStatus = async (status: DocStatus, note?: string) => {
    if (!selectedDoc) return;
    setSaving(true);
    try {
      const updated = await updateDocumentStatus(selectedDoc.id, status, note);
      setSelectedDoc(updated);
      setBanner({ kind: 'success', text: `Status updated to ${status}.` });
      await refreshData();
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Status update failed.' });
    } finally {
      setSaving(false);
    }
  };

  const handleDuplicateAction = async (
    action: 'CONFIRM_DUPLICATE' | 'ALLOW_OVERRIDE',
    note?: string
  ) => {
    if (!selectedDoc) return;
    setSaving(true);
    try {
      const updated = await resolveDuplicate(selectedDoc.id, action, note);
      setSelectedDoc(updated);
      setBanner({
        kind: 'success',
        text: action === 'CONFIRM_DUPLICATE' ? 'Confirmed as duplicate.' : 'Duplicate override allowed.',
      });
      await refreshData();
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Duplicate action failed.' });
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteDoc = async (id: number) => {
    try {
      await deleteDocument(id);
      if (selectedDoc?.id === id) {
        setSelectedDoc(null);
        setTab('queue');
      }
      setBanner({ kind: 'info', text: `Deleted document #${id}.` });
      await refreshData();
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Delete failed.' });
    }
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">
            <FileCheck2 size={20} color="#fff" />
          </div>
          <div>
            <div className="brand-title">DocuVerify IDP</div>
            <div className="brand-sub">Hybrid OCR • OpenCV • GSTIN Compliance</div>
          </div>
        </div>

        <nav className="nav-tabs" aria-label="Primary navigation">
          <button
            className={`nav-tab ${tab === 'dashboard' ? 'active' : ''}`}
            onClick={() => setTab('dashboard')}
          >
            <BarChart3 size={15} /> Dashboard
          </button>
          <button
            className={`nav-tab ${tab === 'queue' ? 'active' : ''}`}
            onClick={() => setTab('queue')}
          >
            <FolderKanban size={15} /> Queue &amp; Upload
          </button>
          <button
            className={`nav-tab ${tab === 'review' ? 'active' : ''}`}
            disabled={!selectedDoc}
            onClick={() => selectedDoc && setTab('review')}
          >
            <ScanSearch size={15} /> Review Workbench
          </button>
        </nav>

        <div className="topbar-right">
          <div
            className="health-pill"
            title={
              health
                ? `OpenCV ${health.opencv_version} • Tesseract: ${
                    health.tesseract_available ? `v${health.tesseract_version}` : 'not installed locally (Docker includes it)'
                  } • AI fallback: ${health.ai_fallback_enabled ? health.ai_fallback_provider : 'off (free mode)'}`
                : 'Connecting...'
            }
          >
            <span className={`dot ${health?.status === 'ok' ? 'ok' : 'warn'}`} />
            <span>
              {health
                ? `CV ${health.opencv_version} • ${health.tesseract_available ? 'OCR Ready' : 'Demo OCR Mode'}`
                : 'Connecting…'}
            </span>
          </div>
        </div>
      </header>

      {banner && (
        <div style={{ maxWidth: 1620, width: '100%', margin: '12px auto 0', padding: '0 24px' }}>
          <div className={`banner banner-${banner.kind}`} style={{ marginBottom: 0 }}>
            <span>{banner.text}</span>
            <button
              onClick={() => setBanner(null)}
              style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'inherit' }}
              aria-label="Dismiss notification"
            >
              <X size={15} />
            </button>
          </div>
        </div>
      )}

      {tab === 'dashboard' && (
        <DashboardView
          metrics={metrics}
          documents={documents}
          onLoadDemo={() => void handleLoadDemo(false)}
          onOpenDoc={(id) => void handleOpenDoc(id)}
          onGoToQueue={() => setTab('queue')}
          busyDemo={busyDemo}
        />
      )}

      {tab === 'queue' && (
        <UploadQueueView
          documents={documents}
          statusFilter={statusFilter}
          typeFilter={typeFilter}
          searchQuery={searchQuery}
          onStatusFilterChange={setStatusFilter}
          onTypeFilterChange={setTypeFilter}
          onSearchChange={setSearchQuery}
          onUploadFiles={(files) => void handleUploadFiles(files)}
          onLoadDemo={(reset) => void handleLoadDemo(reset)}
          onOpenDoc={(id) => void handleOpenDoc(id)}
          onDeleteDoc={(id) => void handleDeleteDoc(id)}
          uploading={uploading}
          busyDemo={busyDemo}
        />
      )}

      {tab === 'review' && selectedDoc && (
        <ReviewWorkspace
          doc={selectedDoc}
          saving={saving}
          onBack={() => setTab('queue')}
          onSaveFields={handleSaveFields}
          onChangeStatus={handleChangeStatus}
          onDuplicateAction={handleDuplicateAction}
          onOpenOtherDoc={(id) => void handleOpenDoc(id)}
        />
      )}
    </div>
  );
}
