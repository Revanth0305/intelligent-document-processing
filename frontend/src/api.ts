import type {
  BatchUploadResponse,
  DashboardMetrics,
  DocStatus,
  DocumentDetail,
  DocumentSummary,
  HealthResponse,
  LineItem,
} from './types';

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

function url(path: string): string {
  return `${API_BASE}${path}`;
}

async function handleJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) msg = String(body.detail);
    } catch {
      // ignore parse failure
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export async function fetchHealth(): Promise<HealthResponse> {
  return handleJson<HealthResponse>(await fetch(url('/api/health')));
}

export async function fetchMetrics(): Promise<DashboardMetrics> {
  return handleJson<DashboardMetrics>(await fetch(url('/api/dashboard/metrics')));
}

export async function fetchDocuments(params?: {
  status?: string;
  doc_type?: string;
  search?: string;
}): Promise<DocumentSummary[]> {
  const qs = new URLSearchParams();
  if (params?.status && params.status !== 'ALL') qs.set('status', params.status);
  if (params?.doc_type && params.doc_type !== 'ALL') qs.set('doc_type', params.doc_type);
  if (params?.search?.trim()) qs.set('search', params.search.trim());
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return handleJson<DocumentSummary[]>(await fetch(url(`/api/documents${suffix}`)));
}

export async function fetchDocument(id: number): Promise<DocumentDetail> {
  return handleJson<DocumentDetail>(await fetch(url(`/api/documents/${id}`)));
}

export async function uploadDocuments(files: File[]): Promise<BatchUploadResponse> {
  const form = new FormData();
  for (const file of files) {
    form.append('files', file);
  }
  return handleJson<BatchUploadResponse>(
    await fetch(url('/api/documents/upload'), {
      method: 'POST',
      body: form,
    })
  );
}

export async function loadDemoPack(reset = false): Promise<BatchUploadResponse> {
  return handleJson<BatchUploadResponse>(
    await fetch(url(`/api/documents/demo-pack?reset_existing_demos=${reset ? 'true' : 'false'}`), {
      method: 'POST',
    })
  );
}

export async function updateDocumentFields(
  id: number,
  payload: Partial<DocumentDetail> & { line_items?: LineItem[]; actor?: string }
): Promise<DocumentDetail> {
  return handleJson<DocumentDetail>(
    await fetch(url(`/api/documents/${id}`), {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
  );
}

export async function updateDocumentStatus(
  id: number,
  status: DocStatus,
  note?: string
): Promise<DocumentDetail> {
  return handleJson<DocumentDetail>(
    await fetch(url(`/api/documents/${id}/status`), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status, note, actor: 'reviewer' }),
    })
  );
}

export async function resolveDuplicate(
  id: number,
  action: 'CONFIRM_DUPLICATE' | 'ALLOW_OVERRIDE',
  note?: string
): Promise<DocumentDetail> {
  return handleJson<DocumentDetail>(
    await fetch(url(`/api/documents/${id}/duplicate-action`), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action, note, actor: 'reviewer' }),
    })
  );
}

export async function deleteDocument(id: number): Promise<void> {
  const res = await fetch(url(`/api/documents/${id}`), { method: 'DELETE' });
  if (!res.ok) throw new Error('Failed to delete document');
}

export function getPreviewUrl(id: number, variant: 'original' | 'processed', cacheKey?: string): string {
  const base = url(`/api/documents/${id}/preview/${variant}`);
  return cacheKey ? `${base}?t=${encodeURIComponent(cacheKey)}` : base;
}

export function getExportUrl(format: 'excel' | 'csv' | 'json', scope: 'verified' | 'all'): string {
  return url(`/api/exports/${format}?scope=${scope}`);
}

export function formatINR(value: number | null | undefined, currency = 'INR'): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  const symbol = currency === 'USD' ? '$' : currency === 'EUR' ? '€' : '₹';
  return `${symbol}${Number(value).toLocaleString('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}
