import { useRef, useState } from 'react';
import {
  UploadCloud,
  Search,
  Sparkles,
  FileSpreadsheet,
  Download,
  Trash2,
  Eye,
  RotateCcw,
} from 'lucide-react';
import type { DocumentSummary } from '../types';
import { formatINR, getExportUrl } from '../api';
import { StatusBadge, RouteBadge } from './StatusBadge';

interface Props {
  documents: DocumentSummary[];
  statusFilter: string;
  typeFilter: string;
  searchQuery: string;
  onStatusFilterChange: (v: string) => void;
  onTypeFilterChange: (v: string) => void;
  onSearchChange: (v: string) => void;
  onUploadFiles: (files: File[]) => void;
  onLoadDemo: (reset: boolean) => void;
  onOpenDoc: (id: number) => void;
  onDeleteDoc: (id: number) => void;
  uploading: boolean;
  busyDemo: boolean;
}

export function UploadQueueView({
  documents,
  statusFilter,
  typeFilter,
  searchQuery,
  onStatusFilterChange,
  onTypeFilterChange,
  onSearchChange,
  onUploadFiles,
  onLoadDemo,
  onOpenDoc,
  onDeleteDoc,
  uploading,
  busyDemo,
}: Props) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    const files = Array.from(e.dataTransfer.files || []);
    if (files.length) onUploadFiles(files);
  };

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1 className="page-title">Document Ingestion &amp; Review Queue</h1>
          <p className="page-subtitle">
            Upload single or batch PDFs/JPGs/PNGs — auto-routed between exact digital extraction and OpenCV + Tesseract OCR
          </p>
        </div>
        <div className="toolbar-group">
          <button className="btn" onClick={() => onLoadDemo(false)} disabled={busyDemo}>
            <Sparkles size={14} /> {busyDemo ? 'Loading…' : 'Load Demo Pack'}
          </button>
          <button className="btn" onClick={() => onLoadDemo(true)} disabled={busyDemo} title="Regenerate fresh demo documents">
            <RotateCcw size={14} /> Reset Demos
          </button>
          <a className="btn btn-success" href={getExportUrl('excel', 'verified')} download>
            <FileSpreadsheet size={14} /> Excel (Verified)
          </a>
          <a className="btn" href={getExportUrl('excel', 'all')} download>
            <FileSpreadsheet size={14} /> Excel (All)
          </a>
          <a className="btn" href={getExportUrl('csv', 'all')} download>
            <Download size={14} /> CSV
          </a>
          <a className="btn" href={getExportUrl('json', 'all')} download>
            <Download size={14} /> JSON
          </a>
        </div>
      </div>

      <div
        className={`dropzone ${dragging ? 'dragging' : ''}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        onClick={() => inputRef.current?.click()}
      >
        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".pdf,.png,.jpg,.jpeg,.webp,.tif,.tiff"
          style={{ display: 'none' }}
          onChange={(e) => {
            const files = Array.from(e.target.files || []);
            if (files.length) onUploadFiles(files);
            e.target.value = '';
          }}
        />
        <UploadCloud size={36} color={dragging ? '#60a5fa' : '#94a3b8'} />
        <div className="dropzone-title">
          {uploading ? 'Running hybrid OCR, OpenCV & GSTIN validation…' : 'Drag & drop Invoices or Purchase Orders here'}
        </div>
        <div className="dropzone-sub">
          Supports digital PDFs, scanned PDFs, JPG, PNG, TIFF, WEBP • Up to 10 files per batch (15 MB each)
        </div>
      </div>

      <div className="toolbar">
        <div className="toolbar-group">
          <div style={{ position: 'relative' }}>
            <Search
              size={14}
              color="#64748b"
              style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)' }}
            />
            <input
              className="input"
              style={{ paddingLeft: 32, minWidth: 250 }}
              placeholder="Search invoice #, vendor, GSTIN, PO…"
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
            />
          </div>
          <select className="select" value={statusFilter} onChange={(e) => onStatusFilterChange(e.target.value)}>
            <option value="ALL">All Statuses</option>
            <option value="VERIFIED">Verified</option>
            <option value="NEEDS_REVIEW">Needs Review</option>
            <option value="DUPLICATE">Duplicate</option>
            <option value="REJECTED">Rejected</option>
          </select>
          <select className="select" value={typeFilter} onChange={(e) => onTypeFilterChange(e.target.value)}>
            <option value="ALL">All Types</option>
            <option value="INVOICE">Invoices</option>
            <option value="PURCHASE_ORDER">Purchase Orders</option>
          </select>
        </div>
        <div className="text-muted" style={{ fontSize: 12.5 }}>
          Showing <strong style={{ color: '#f1f5f9' }}>{documents.length}</strong> document(s)
        </div>
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>#</th>
              <th>Invoice / PO</th>
              <th>Vendor &amp; GSTIN</th>
              <th>Date</th>
              <th>Pipeline Route</th>
              <th>Conf.</th>
              <th>Compliance</th>
              <th>Status</th>
              <th className="text-right">Grand Total</th>
              <th className="text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {documents.length === 0 ? (
              <tr>
                <td colSpan={10} style={{ textAlign: 'center', padding: 36, color: '#64748b' }}>
                  No matching documents. Upload a file above or click <strong>Load Demo Pack</strong>.
                </td>
              </tr>
            ) : (
              documents.map((d) => (
                <tr key={d.id}>
                  <td className="mono text-muted">#{d.id}</td>
                  <td>
                    <div style={{ fontWeight: 600 }}>{d.invoice_number || '—'}</div>
                    <div className="text-muted" style={{ fontSize: 11 }}>
                      {d.doc_type === 'PURCHASE_ORDER' ? 'PO' : 'INV'} • {d.filename}
                    </div>
                  </td>
                  <td>
                    <div>{d.vendor_name || '—'}</div>
                    <div className="mono text-muted" style={{ fontSize: 11 }}>
                      {d.vendor_gstin || 'Missing'} {d.vendor_state ? `(${d.vendor_state})` : ''}
                    </div>
                  </td>
                  <td className="mono" style={{ fontSize: 12 }}>{d.invoice_date || '—'}</td>
                  <td>
                    <RouteBadge route={d.doc_route} />
                    <div className="text-muted" style={{ fontSize: 10.5, marginTop: 2 }}>{d.ocr_engine}</div>
                  </td>
                  <td className="mono" style={{ fontSize: 12 }}>
                    <span style={{ color: d.overall_confidence >= 85 ? '#6ee7b7' : d.overall_confidence >= 60 ? '#fcd34d' : '#fca5a5' }}>
                      {d.overall_confidence.toFixed(0)}%
                    </span>
                  </td>
                  <td className="mono" style={{ fontSize: 12 }}>
                    <span style={{ color: '#6ee7b7' }}>{d.pass_count}✓</span>{' '}
                    <span style={{ color: '#fcd34d' }}>{d.warning_count}!</span>{' '}
                    <span style={{ color: '#fca5a5' }}>{d.fail_count}✗</span>
                  </td>
                  <td><StatusBadge status={d.status} /></td>
                  <td className="text-right mono" style={{ fontWeight: 600 }}>
                    {formatINR(d.grand_total, d.currency)}
                  </td>
                  <td className="text-right">
                    <div className="toolbar-group" style={{ justifyContent: 'flex-end' }}>
                      <button className="btn btn-sm btn-primary" onClick={() => onOpenDoc(d.id)}>
                        <Eye size={13} /> Review
                      </button>
                      <button
                        className="btn btn-sm btn-icon btn-danger"
                        onClick={() => onDeleteDoc(d.id)}
                        title="Delete document"
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
