import { useEffect, useState } from 'react';
import {
  ArrowLeft,
  CheckCircle2,
  XCircle,
  ZoomIn,
  ZoomOut,
  RotateCw,
  RefreshCw,
  Plus,
  Trash2,
  AlertTriangle,
  Copy,
  History,
  Terminal,
  ExternalLink,
} from 'lucide-react';
import type { DocumentDetail, DocStatus, LineItem } from '../types';
import { formatINR, getPreviewUrl } from '../api';
import { StatusBadge, SeverityBadge, RouteBadge, ConfidenceLabel } from './StatusBadge';

interface Props {
  doc: DocumentDetail;
  saving: boolean;
  onBack: () => void;
  onSaveFields: (payload: Partial<DocumentDetail> & { line_items?: LineItem[] }) => Promise<void>;
  onChangeStatus: (status: DocStatus, note?: string) => Promise<void>;
  onDuplicateAction: (action: 'CONFIRM_DUPLICATE' | 'ALLOW_OVERRIDE', note?: string) => Promise<void>;
  onOpenOtherDoc: (id: number) => void;
}

export function ReviewWorkspace({
  doc,
  saving,
  onBack,
  onSaveFields,
  onChangeStatus,
  onDuplicateAction,
  onOpenOtherDoc,
}: Props) {
  const [previewMode, setPreviewMode] = useState<'original' | 'processed'>(
    doc.doc_route === 'digital_pdf' ? 'original' : 'processed'
  );
  const [zoom, setZoom] = useState(1);
  const [rotation, setRotation] = useState(0);
  const [showRawText, setShowRawText] = useState(false);

  const [form, setForm] = useState({
    doc_type: doc.doc_type,
    invoice_number: doc.invoice_number || '',
    invoice_date: doc.invoice_date || '',
    due_date: doc.due_date || '',
    vendor_name: doc.vendor_name || '',
    vendor_gstin: doc.vendor_gstin || '',
    buyer_name: doc.buyer_name || '',
    buyer_gstin: doc.buyer_gstin || '',
    place_of_supply: doc.place_of_supply || '',
    po_reference: doc.po_reference || '',
    payment_terms: doc.payment_terms || '',
    currency: doc.currency || 'INR',
    subtotal: doc.subtotal ?? '',
    cgst: doc.cgst ?? '',
    sgst: doc.sgst ?? '',
    igst: doc.igst ?? '',
    discount: doc.discount ?? '',
    round_off: doc.round_off ?? '',
    grand_total: doc.grand_total ?? '',
    reviewer_notes: doc.reviewer_notes || '',
  });
  const [lineItems, setLineItems] = useState<LineItem[]>(doc.line_items || []);

  useEffect(() => {
    setForm({
      doc_type: doc.doc_type,
      invoice_number: doc.invoice_number || '',
      invoice_date: doc.invoice_date || '',
      due_date: doc.due_date || '',
      vendor_name: doc.vendor_name || '',
      vendor_gstin: doc.vendor_gstin || '',
      buyer_name: doc.buyer_name || '',
      buyer_gstin: doc.buyer_gstin || '',
      place_of_supply: doc.place_of_supply || '',
      po_reference: doc.po_reference || '',
      payment_terms: doc.payment_terms || '',
      currency: doc.currency || 'INR',
      subtotal: doc.subtotal ?? '',
      cgst: doc.cgst ?? '',
      sgst: doc.sgst ?? '',
      igst: doc.igst ?? '',
      discount: doc.discount ?? '',
      round_off: doc.round_off ?? '',
      grand_total: doc.grand_total ?? '',
      reviewer_notes: doc.reviewer_notes || '',
    });
    setLineItems(doc.line_items || []);
    setPreviewMode(doc.doc_route === 'digital_pdf' ? 'original' : 'processed');
    setZoom(1);
    setRotation(0);
  }, [doc.id, doc.updated_at]);

  // Compute field-level border class from live validation results & confidence
  const fieldStateClass = (fieldName: string): string => {
    const related = doc.validations.filter((v) => v.field_name === fieldName);
    if (related.some((v) => v.severity === 'FAIL')) return 'state-fail';
    if (related.some((v) => v.severity === 'WARNING')) return 'state-warn';
    const conf = doc.field_confidences?.[fieldName];
    if (related.some((v) => v.severity === 'PASS') || (conf !== undefined && conf >= 85)) return 'state-pass';
    if (conf !== undefined && conf > 0 && conf < 60) return 'state-warn';
    return '';
  };

  const toNumOrNull = (val: string | number): number | null => {
    if (val === '' || val === null || val === undefined) return null;
    const n = Number(val);
    return Number.isNaN(n) ? null : n;
  };

  const handleSave = async () => {
    await onSaveFields({
      doc_type: form.doc_type,
      invoice_number: form.invoice_number || null,
      invoice_date: form.invoice_date || null,
      due_date: form.due_date || null,
      vendor_name: form.vendor_name || null,
      vendor_gstin: form.vendor_gstin || null,
      buyer_name: form.buyer_name || null,
      buyer_gstin: form.buyer_gstin || null,
      place_of_supply: form.place_of_supply || null,
      po_reference: form.po_reference || null,
      payment_terms: form.payment_terms || null,
      currency: form.currency || 'INR',
      subtotal: toNumOrNull(form.subtotal),
      cgst: toNumOrNull(form.cgst),
      sgst: toNumOrNull(form.sgst),
      igst: toNumOrNull(form.igst),
      discount: toNumOrNull(form.discount),
      round_off: toNumOrNull(form.round_off),
      grand_total: toNumOrNull(form.grand_total),
      reviewer_notes: form.reviewer_notes || null,
      line_items: lineItems.map((li, idx) => ({ ...li, line_order: idx })),
    });
  };

  const updateLine = (idx: number, patch: Partial<LineItem>) => {
    setLineItems((prev) =>
      prev.map((row, i) => {
        if (i !== idx) return row;
        const next = { ...row, ...patch };
        if ('quantity' in patch || 'unit_price' in patch) {
          next.line_amount = Number((Number(next.quantity || 0) * Number(next.unit_price || 0)).toFixed(2));
        }
        return next;
      })
    );
  };

  const unresolvedDups = doc.duplicate_matches.filter((d) => !d.resolved);
  const meta = doc.preprocessing_meta || {};

  return (
    <div className="page">
      {/* Header Bar */}
      <div className="page-header" style={{ marginBottom: 14 }}>
        <div className="toolbar-group">
          <button className="btn btn-sm" onClick={onBack}>
            <ArrowLeft size={14} /> Queue
          </button>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 9, flexWrap: 'wrap' }}>
              <h1 className="page-title" style={{ fontSize: 19 }}>
                {doc.invoice_number || doc.filename}
              </h1>
              <StatusBadge status={doc.status} />
              <RouteBadge route={doc.doc_route} />
            </div>
            <p className="page-subtitle">
              Doc #{doc.id} • {doc.filename} • Engine: <span className="mono">{doc.ocr_engine}</span> • {doc.processing_time_ms} ms • Confidence: <strong>{doc.overall_confidence.toFixed(1)}%</strong>
            </p>
          </div>
        </div>

        <div className="toolbar-group">
          <button className="btn" onClick={handleSave} disabled={saving}>
            <RefreshCw size={14} /> {saving ? 'Validating…' : 'Save & Re-Validate'}
          </button>
          <button
            className="btn btn-success"
            onClick={() => onChangeStatus('VERIFIED', 'Approved by human reviewer')}
            disabled={saving}
          >
            <CheckCircle2 size={14} /> Mark Verified
          </button>
          <button
            className="btn"
            onClick={() => onChangeStatus('NEEDS_REVIEW', 'Sent back for further review')}
            disabled={saving}
          >
            <AlertTriangle size={14} /> Needs Review
          </button>
          <button
            className="btn btn-danger"
            onClick={() => onChangeStatus('REJECTED', 'Rejected during review')}
            disabled={saving}
          >
            <XCircle size={14} /> Reject
          </button>
        </div>
      </div>

      {/* Split-Screen Workbench */}
      <div className="review-grid">
        {/* LEFT: Original / OpenCV Preprocessed Document Preview */}
        <div className="preview-panel">
          <div className="preview-toolbar">
            <div className="segmented">
              <button
                className={previewMode === 'original' ? 'active' : ''}
                onClick={() => setPreviewMode('original')}
              >
                Original
              </button>
              <button
                className={previewMode === 'processed' ? 'active' : ''}
                onClick={() => setPreviewMode('processed')}
              >
                OpenCV Preprocessed
              </button>
            </div>
            <div className="toolbar-group">
              <button className="btn btn-sm btn-icon" onClick={() => setZoom((z) => Math.max(0.6, +(z - 0.2).toFixed(1)))} title="Zoom out">
                <ZoomOut size={14} />
              </button>
              <span className="mono" style={{ fontSize: 11.5 }}>{Math.round(zoom * 100)}%</span>
              <button className="btn btn-sm btn-icon" onClick={() => setZoom((z) => Math.min(2.4, +(z + 0.2).toFixed(1)))} title="Zoom in">
                <ZoomIn size={14} />
              </button>
              <button className="btn btn-sm btn-icon" onClick={() => setRotation((r) => (r + 90) % 360)} title="Rotate 90°">
                <RotateCw size={14} />
              </button>
            </div>
          </div>

          <div className="preview-canvas">
            {doc.has_original_preview || doc.has_processed_preview ? (
              <img
                src={getPreviewUrl(doc.id, previewMode, doc.updated_at)}
                alt={`${doc.filename} ${previewMode} preview`}
                style={{
                  transform: `scale(${zoom}) rotate(${rotation}deg)`,
                }}
              />
            ) : (
              <div style={{ color: '#64748b', padding: 30, textAlign: 'center', fontSize: 13 }}>
                No raster preview available for this document.
              </div>
            )}
          </div>

          <div className="cv-strip">
            <span>
              <strong>Skew:</strong>{' '}
              <span className="mono">
                {meta.skew_angle_deg !== undefined ? `${meta.skew_angle_deg >= 0 ? '+' : ''}${meta.skew_angle_deg}°` : '0.0°'}
              </span>
              {meta.deskew_applied ? ' (deskewed ✓)' : ''}
            </span>
            {meta.contrast_before !== undefined && meta.contrast_after !== undefined && (
              <span>
                <strong>Contrast:</strong>{' '}
                <span className="mono">
                  {meta.contrast_before} → {meta.contrast_after}
                </span>
              </span>
            )}
            {meta.steps && meta.steps.length > 0 && (
              <span>
                <strong>Pipeline:</strong> <span className="mono">{meta.steps.join(' → ')}</span>
              </span>
            )}
          </div>
        </div>

        {/* RIGHT: Duplicate Alert + Form + Line Items + Compliance Rules + Audit */}
        <div className="review-right">
          {/* Duplicate Side-by-Side Comparison */}
          {doc.duplicate_matches.length > 0 && (
            <div className="dup-card">
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 7, fontWeight: 700, color: '#fca5a5' }}>
                  <Copy size={16} />
                  {unresolvedDups.length > 0 ? 'Duplicate Invoice Alert' : 'Duplicate Match (Resolved)'}
                </div>
                <span className="badge badge-fail">
                  {doc.duplicate_matches[0].match_layer} • {doc.duplicate_matches[0].similarity_score}% match
                </span>
              </div>
              <div style={{ fontSize: 12.5 }}>{doc.duplicate_matches[0].reason}</div>
              <div className="dup-compare">
                <div className="dup-col">
                  <div className="text-muted" style={{ fontSize: 11, fontWeight: 600 }}>THIS DOCUMENT (#{doc.id})</div>
                  <div><strong>{doc.invoice_number || '—'}</strong></div>
                  <div className="mono">{doc.vendor_gstin || '—'}</div>
                  <div>Date: {doc.invoice_date || '—'}</div>
                  <div className="mono">Total: {formatINR(doc.grand_total)}</div>
                </div>
                <div className="dup-col">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span className="text-muted" style={{ fontSize: 11, fontWeight: 600 }}>
                      MATCHED (#{doc.duplicate_matches[0].matched_document_id})
                    </span>
                    <button
                      className="btn btn-sm"
                      style={{ padding: '2px 7px', fontSize: 11 }}
                      onClick={() => onOpenOtherDoc(doc.duplicate_matches[0].matched_document_id)}
                    >
                      Open <ExternalLink size={11} />
                    </button>
                  </div>
                  <div><strong>{doc.duplicate_matches[0].matched_invoice_number || '—'}</strong></div>
                  <div className="mono">{doc.duplicate_matches[0].matched_vendor_gstin || '—'}</div>
                  <div>Date: {doc.duplicate_matches[0].matched_invoice_date || '—'}</div>
                  <div className="mono">Total: {formatINR(doc.duplicate_matches[0].matched_grand_total)}</div>
                </div>
              </div>
              {unresolvedDups.length > 0 && (
                <div className="toolbar-group">
                  <button
                    className="btn btn-sm btn-danger"
                    disabled={saving}
                    onClick={() => onDuplicateAction('CONFIRM_DUPLICATE')}
                  >
                    Confirm Duplicate (Block)
                  </button>
                  <button
                    className="btn btn-sm btn-success"
                    disabled={saving}
                    onClick={() => onDuplicateAction('ALLOW_OVERRIDE')}
                  >
                    Allow Override
                  </button>
                </div>
              )}
            </div>
          )}

          {/* Structured Header Fields */}
          <div className="card">
            <div className="card-title">
              <span>Structured Header &amp; GST Fields</span>
              <span className="text-muted" style={{ fontSize: 11.5 }}>
                Edit any field &amp; click <strong>Save &amp; Re-Validate</strong> to flip rule checks live
              </span>
            </div>

            <div className="form-grid">
              <div className="field">
                <label className="field-label">
                  <span>Document Type</span>
                  <ConfidenceLabel value={doc.field_confidences?.doc_type} />
                </label>
                <select
                  className="field-input"
                  value={form.doc_type}
                  onChange={(e) => setForm({ ...form, doc_type: e.target.value as 'INVOICE' | 'PURCHASE_ORDER' })}
                >
                  <option value="INVOICE">INVOICE</option>
                  <option value="PURCHASE_ORDER">PURCHASE_ORDER</option>
                </select>
              </div>

              <div className="field">
                <label className="field-label">
                  <span>Invoice / PO #</span>
                  <ConfidenceLabel value={doc.field_confidences?.invoice_number} />
                </label>
                <input
                  className={`field-input mono ${fieldStateClass('invoice_number')}`}
                  value={form.invoice_number}
                  onChange={(e) => setForm({ ...form, invoice_number: e.target.value })}
                />
              </div>

              <div className="field">
                <label className="field-label">
                  <span>Invoice / PO Date</span>
                  <ConfidenceLabel value={doc.field_confidences?.invoice_date} />
                </label>
                <input
                  className={`field-input mono ${fieldStateClass('invoice_date')}`}
                  value={form.invoice_date}
                  placeholder="YYYY-MM-DD"
                  onChange={(e) => setForm({ ...form, invoice_date: e.target.value })}
                />
              </div>

              <div className="field">
                <label className="field-label">
                  <span>Due / Delivery Date</span>
                  <ConfidenceLabel value={doc.field_confidences?.due_date} />
                </label>
                <input
                  className={`field-input mono ${fieldStateClass('due_date')}`}
                  value={form.due_date}
                  placeholder="YYYY-MM-DD"
                  onChange={(e) => setForm({ ...form, due_date: e.target.value })}
                />
              </div>

              <div className="field">
                <label className="field-label">
                  <span>Vendor Name</span>
                  <ConfidenceLabel value={doc.field_confidences?.vendor_name} />
                </label>
                <input
                  className={`field-input ${fieldStateClass('vendor_name')}`}
                  value={form.vendor_name}
                  onChange={(e) => setForm({ ...form, vendor_name: e.target.value })}
                />
              </div>

              <div className="field">
                <label className="field-label">
                  <span>Vendor GSTIN</span>
                  <ConfidenceLabel value={doc.field_confidences?.vendor_gstin} />
                </label>
                <input
                  className={`field-input mono ${fieldStateClass('vendor_gstin')}`}
                  value={form.vendor_gstin}
                  onChange={(e) => setForm({ ...form, vendor_gstin: e.target.value.toUpperCase() })}
                />
                {doc.vendor_state && (
                  <span className="field-hint">Detected State: <strong>{doc.vendor_state}</strong></span>
                )}
              </div>

              <div className="field">
                <label className="field-label">
                  <span>Buyer Name</span>
                  <ConfidenceLabel value={doc.field_confidences?.buyer_name} />
                </label>
                <input
                  className="field-input"
                  value={form.buyer_name}
                  onChange={(e) => setForm({ ...form, buyer_name: e.target.value })}
                />
              </div>

              <div className="field">
                <label className="field-label">
                  <span>Buyer GSTIN</span>
                  <ConfidenceLabel value={doc.field_confidences?.buyer_gstin} />
                </label>
                <input
                  className={`field-input mono ${fieldStateClass('buyer_gstin')}`}
                  value={form.buyer_gstin}
                  onChange={(e) => setForm({ ...form, buyer_gstin: e.target.value.toUpperCase() })}
                />
                {doc.buyer_state && (
                  <span className="field-hint">Detected State: <strong>{doc.buyer_state}</strong></span>
                )}
              </div>

              <div className="field">
                <label className="field-label">
                  <span>PO Reference #</span>
                  <ConfidenceLabel value={doc.field_confidences?.po_reference} />
                </label>
                <div style={{ display: 'flex', gap: 6 }}>
                  <input
                    className={`field-input mono ${fieldStateClass('po_reference')}`}
                    value={form.po_reference}
                    onChange={(e) => setForm({ ...form, po_reference: e.target.value })}
                  />
                  {doc.matched_po_id && (
                    <button className="btn btn-sm" onClick={() => onOpenOtherDoc(doc.matched_po_id!)} title="Open matched PO">
                      PO <ExternalLink size={12} />
                    </button>
                  )}
                </div>
              </div>

              <div className="field">
                <label className="field-label">
                  <span>Place of Supply</span>
                  <ConfidenceLabel value={doc.field_confidences?.place_of_supply} />
                </label>
                <input
                  className="field-input"
                  value={form.place_of_supply}
                  onChange={(e) => setForm({ ...form, place_of_supply: e.target.value })}
                />
              </div>

              <div className="field">
                <label className="field-label">
                  <span>Payment Terms</span>
                </label>
                <input
                  className="field-input"
                  placeholder="e.g. Net 30"
                  value={form.payment_terms}
                  onChange={(e) => setForm({ ...form, payment_terms: e.target.value })}
                />
              </div>

              <div className="field">
                <label className="field-label">
                  <span>Currency</span>
                </label>
                <select
                  className="field-input mono"
                  value={form.currency}
                  onChange={(e) => setForm({ ...form, currency: e.target.value })}
                >
                  <option value="INR">INR (₹)</option>
                  <option value="USD">USD ($)</option>
                  <option value="EUR">EUR (€)</option>
                </select>
              </div>
            </div>

            <div style={{ marginTop: 14, paddingTop: 12, borderTop: '1px solid var(--border-subtle)' }}>
              <div className="text-secondary" style={{ fontSize: 12, fontWeight: 600, marginBottom: 10 }}>
                Financial Totals ({form.currency})
              </div>
              <div className="form-grid" style={{ gridTemplateColumns: 'repeat(4, minmax(0, 1fr))' }}>
                <div className="field">
                  <label className="field-label">Subtotal</label>
                  <input
                    type="number"
                    step="0.01"
                    className={`field-input mono ${fieldStateClass('subtotal')}`}
                    value={form.subtotal}
                    onChange={(e) => setForm({ ...form, subtotal: e.target.value })}
                  />
                </div>
                <div className="field">
                  <label className="field-label">CGST</label>
                  <input
                    type="number"
                    step="0.01"
                    className={`field-input mono ${fieldStateClass('cgst')}`}
                    value={form.cgst}
                    onChange={(e) => setForm({ ...form, cgst: e.target.value })}
                  />
                </div>
                <div className="field">
                  <label className="field-label">SGST</label>
                  <input
                    type="number"
                    step="0.01"
                    className={`field-input mono ${fieldStateClass('sgst')}`}
                    value={form.sgst}
                    onChange={(e) => setForm({ ...form, sgst: e.target.value })}
                  />
                </div>
                <div className="field">
                  <label className="field-label">IGST</label>
                  <input
                    type="number"
                    step="0.01"
                    className={`field-input mono ${fieldStateClass('igst')}`}
                    value={form.igst}
                    onChange={(e) => setForm({ ...form, igst: e.target.value })}
                  />
                </div>
                <div className="field">
                  <label className="field-label">Discount</label>
                  <input
                    type="number"
                    step="0.01"
                    className="field-input mono"
                    value={form.discount}
                    onChange={(e) => setForm({ ...form, discount: e.target.value })}
                  />
                </div>
                <div className="field">
                  <label className="field-label">Round-Off</label>
                  <input
                    type="number"
                    step="0.01"
                    className="field-input mono"
                    value={form.round_off}
                    onChange={(e) => setForm({ ...form, round_off: e.target.value })}
                  />
                </div>
                <div className="field" style={{ gridColumn: 'span 2' }}>
                  <label className="field-label">Grand Total</label>
                  <input
                    type="number"
                    step="0.01"
                    className={`field-input mono ${fieldStateClass('grand_total')}`}
                    style={{ fontWeight: 700 }}
                    value={form.grand_total}
                    onChange={(e) => setForm({ ...form, grand_total: e.target.value })}
                  />
                </div>
              </div>
            </div>
          </div>

          {/* Compliance & Validation Checklist */}
          <div className="card">
            <div className="card-title">
              <span>Compliance &amp; Rule Validation Checklist</span>
              <span className="mono" style={{ fontSize: 12 }}>
                <span style={{ color: '#6ee7b7' }}>{doc.pass_count} Pass</span> •{' '}
                <span style={{ color: '#fcd34d' }}>{doc.warning_count} Warn</span> •{' '}
                <span style={{ color: '#fca5a5' }}>{doc.fail_count} Fail</span>
              </span>
            </div>
            <div className="rule-list">
              {doc.validations.map((rule) => (
                <div key={rule.id} className={`rule-item ${rule.severity}`}>
                  <div className="rule-head">
                    <span>
                      {rule.title} <span className="text-muted mono" style={{ fontSize: 10.5 }}>[{rule.category}]</span>
                    </span>
                    <SeverityBadge severity={rule.severity} />
                  </div>
                  <div className="text-secondary">{rule.message}</div>
                  {rule.hint && <div className="rule-hint">💡 Hint: {rule.hint}</div>}
                </div>
              ))}
            </div>
          </div>

          {/* Editable Line Items */}
          <div className="card">
            <div className="card-title">
              <span>Line Items ({lineItems.length})</span>
              <button
                className="btn btn-sm"
                onClick={() =>
                  setLineItems((prev) => [
                    ...prev,
                    {
                      line_order: prev.length,
                      description: '',
                      hsn_sac: '',
                      quantity: 1,
                      unit_price: 0,
                      tax_percent: 18,
                      line_amount: 0,
                      confidence: 100,
                    },
                  ])
                }
              >
                <Plus size={13} /> Add Row
              </button>
            </div>
            <div className="table-wrap" style={{ border: 'none' }}>
              <table style={{ minWidth: 640 }}>
                <thead>
                  <tr>
                    <th style={{ minWidth: 165 }}>Description</th>
                    <th style={{ width: 92 }}>HSN/SAC</th>
                    <th style={{ width: 68 }}>Qty</th>
                    <th style={{ width: 98 }}>Rate</th>
                    <th style={{ width: 68 }}>Tax %</th>
                    <th style={{ width: 102 }}>Amount</th>
                    <th style={{ width: 42 }} />
                  </tr>
                </thead>
                <tbody>
                  {lineItems.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="text-muted" style={{ textAlign: 'center', padding: 14 }}>
                        No line items extracted — click Add Row to enter manually.
                      </td>
                    </tr>
                  ) : (
                    lineItems.map((li, idx) => (
                      <tr key={idx}>
                        <td>
                          <input
                            className="field-input"
                            style={{ padding: '5px 7px' }}
                            value={li.description}
                            onChange={(e) => updateLine(idx, { description: e.target.value })}
                          />
                        </td>
                        <td>
                          <input
                            className="field-input mono"
                            style={{ padding: '5px 7px' }}
                            value={li.hsn_sac || ''}
                            onChange={(e) => updateLine(idx, { hsn_sac: e.target.value })}
                          />
                        </td>
                        <td>
                          <input
                            type="number"
                            className="field-input mono"
                            style={{ padding: '5px 7px' }}
                            value={li.quantity}
                            onChange={(e) => updateLine(idx, { quantity: Number(e.target.value) })}
                          />
                        </td>
                        <td>
                          <input
                            type="number"
                            step="0.01"
                            className="field-input mono"
                            style={{ padding: '5px 7px' }}
                            value={li.unit_price}
                            onChange={(e) => updateLine(idx, { unit_price: Number(e.target.value) })}
                          />
                        </td>
                        <td>
                          <input
                            type="number"
                            step="0.1"
                            className="field-input mono"
                            style={{ padding: '5px 7px' }}
                            value={li.tax_percent}
                            onChange={(e) => updateLine(idx, { tax_percent: Number(e.target.value) })}
                          />
                        </td>
                        <td>
                          <input
                            type="number"
                            step="0.01"
                            className="field-input mono"
                            style={{ padding: '5px 7px' }}
                            value={li.line_amount}
                            onChange={(e) => updateLine(idx, { line_amount: Number(e.target.value) })}
                          />
                        </td>
                        <td>
                          <button
                            className="btn btn-sm btn-icon btn-danger"
                            onClick={() => setLineItems((prev) => prev.filter((_, i) => i !== idx))}
                            title="Remove row"
                          >
                            <Trash2 size={12} />
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Processing Logs & Raw OCR Transcript */}
          <div className="card">
            <div className="card-title">
              <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <Terminal size={14} /> Processing Logs &amp; OCR Transcript
              </span>
              <button className="btn btn-sm" onClick={() => setShowRawText((v) => !v)}>
                {showRawText ? 'Show Logs' : 'Show Raw Text'}
              </button>
            </div>
            <div className="log-box">
              {showRawText
                ? doc.raw_text || '(No extracted text)'
                : (doc.processing_logs || []).map((l, i) => `[${i + 1}] ${l}`).join('\n') || '(No logs)'}
            </div>
          </div>

          {/* Audit Trail */}
          <div className="card">
            <div className="card-title">
              <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <History size={14} /> Audit Trail ({doc.audit_logs.length})
              </span>
            </div>
            <div>
              {doc.audit_logs.map((entry) => (
                <div key={entry.id} className="audit-row">
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                    <span>
                      <strong style={{ color: '#93c5fd' }}>{entry.action}</strong>
                      {entry.field_name ? ` • ${entry.field_name}` : ''}
                    </span>
                    <span className="text-muted mono" style={{ fontSize: 11 }}>
                      {new Date(entry.created_at).toLocaleString()}
                    </span>
                  </div>
                  {(entry.old_value !== null || entry.new_value !== null) && entry.old_value !== entry.new_value && (
                    <div className="mono text-secondary" style={{ fontSize: 11.5, marginTop: 2 }}>
                      {entry.old_value || '(empty)'} → <span style={{ color: '#6ee7b7' }}>{entry.new_value || '(empty)'}</span>
                    </div>
                  )}
                  {entry.note && <div className="text-muted" style={{ fontSize: 11.5 }}>{entry.note}</div>}
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
