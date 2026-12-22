import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  LineChart,
  Line,
  CartesianGrid,
  Legend,
} from 'recharts';
import {
  CheckCircle2,
  AlertTriangle,
  Copy,
  FileSpreadsheet,
  Sparkles,
  IndianRupee,
  FileCheck2,
  ShieldAlert,
  ArrowRight,
} from 'lucide-react';
import type { DashboardMetrics, DocumentSummary } from '../types';
import { formatINR, getExportUrl } from '../api';
import { StatusBadge, RouteBadge } from './StatusBadge';

interface Props {
  metrics: DashboardMetrics | null;
  documents: DocumentSummary[];
  onLoadDemo: () => void;
  onOpenDoc: (id: number) => void;
  onGoToQueue: () => void;
  busyDemo: boolean;
}

const STATUS_COLORS: Record<string, string> = {
  VERIFIED: '#10b981',
  NEEDS_REVIEW: '#f59e0b',
  DUPLICATE: '#ef4444',
  REJECTED: '#64748b',
  PROCESSING: '#3b82f6',
};

const TOOLTIP_STYLE = {
  backgroundColor: '#0f172a',
  border: '1px solid #233252',
  borderRadius: '8px',
  fontSize: '12px',
  color: '#f1f5f9',
};

export function DashboardView({
  metrics,
  documents,
  onLoadDemo,
  onOpenDoc,
  onGoToQueue,
  busyDemo,
}: Props) {
  const hasDocs = (metrics?.total_processed || 0) > 0;

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1 className="page-title">Operations &amp; Compliance Dashboard</h1>
          <p className="page-subtitle">
            Real-time hybrid OCR accuracy, Indian GSTIN validation insights, duplicate prevention &amp; GST tax totals
          </p>
        </div>
        <div className="toolbar-group">
          <button className="btn btn-primary" onClick={onLoadDemo} disabled={busyDemo}>
            <Sparkles size={15} /> {busyDemo ? 'Loading Demo Pack...' : 'Load 1-Click Demo Pack'}
          </button>
          <a className="btn" href={getExportUrl('excel', 'all')} download>
            <FileSpreadsheet size={15} /> Export Excel
          </a>
        </div>
      </div>

      {!hasDocs ? (
        <div className="empty-hero">
          <Sparkles size={32} color="#60a5fa" />
          <h3>Launch the 5-Document Live IDP Demo Pack</h3>
          <p>
            Zero uploads needed. Click below to generate &amp; process a matching Purchase Order,
            a clean Karnataka GST Invoice, a skewed &amp; noisy scanned PNG (triggering OpenCV deskew),
            a tampered invoice (bad Mod-36 GSTIN + IGST/math errors), and a fuzzy duplicate re-upload.
          </p>
          <div className="toolbar-group">
            <button className="btn btn-primary" onClick={onLoadDemo} disabled={busyDemo}>
              <Sparkles size={15} /> {busyDemo ? 'Processing 5 Samples...' : 'Load Demo Pack Now'}
            </button>
            <button className="btn" onClick={onGoToQueue}>
              Or Upload Your Own PDF / Image <ArrowRight size={14} />
            </button>
          </div>
        </div>
      ) : (
        <>
          <div className="kpi-grid">
            <div className="kpi-card">
              <div className="kpi-label">
                <span>Total Processed</span>
                <FileCheck2 size={15} color="#60a5fa" />
              </div>
              <div className="kpi-value">{metrics?.total_processed}</div>
              <div className="kpi-meta">Avg {metrics?.avg_processing_ms ?? 0} ms / doc • {metrics?.avg_confidence ?? 0}% conf</div>
            </div>

            <div className="kpi-card">
              <div className="kpi-label">
                <span>Auto-Pass Rate</span>
                <CheckCircle2 size={15} color="#10b981" />
              </div>
              <div className="kpi-value" style={{ color: '#6ee7b7' }}>
                {metrics?.auto_pass_rate.toFixed(1)}%
              </div>
              <div className="kpi-meta">{metrics?.verified_count} verified documents</div>
            </div>

            <div className="kpi-card">
              <div className="kpi-label">
                <span>Needs Review</span>
                <AlertTriangle size={15} color="#f59e0b" />
              </div>
              <div className="kpi-value" style={{ color: '#fcd34d' }}>
                {metrics?.needs_review_count}
              </div>
              <div className="kpi-meta">Flagged by compliance/OCR rules</div>
            </div>

            <div className="kpi-card">
              <div className="kpi-label">
                <span>Duplicates Blocked</span>
                <Copy size={15} color="#ef4444" />
              </div>
              <div className="kpi-value" style={{ color: '#fca5a5' }}>
                {metrics?.duplicates_blocked}
              </div>
              <div className="kpi-meta">Hash + Business Key + Fuzzy</div>
            </div>

            <div className="kpi-card">
              <div className="kpi-label">
                <span>Verified Value</span>
                <IndianRupee size={15} color="#38bdf8" />
              </div>
              <div className="kpi-value" style={{ fontSize: '20px' }}>
                {formatINR(metrics?.total_verified_value)}
              </div>
              <div className="kpi-meta">Active pipeline: {formatINR(metrics?.total_pipeline_value)}</div>
            </div>

            <div className="kpi-card">
              <div className="kpi-label">
                <span>Total GST Breakdown</span>
                <ShieldAlert size={15} color="#a78bfa" />
              </div>
              <div className="kpi-value" style={{ fontSize: '20px' }}>
                {formatINR(metrics?.total_gst)}
              </div>
              <div className="kpi-meta">
                C: ₹{((metrics?.total_cgst || 0) / 1000).toFixed(1)}k • S: ₹{((metrics?.total_sgst || 0) / 1000).toFixed(1)}k • I: ₹{((metrics?.total_igst || 0) / 1000).toFixed(1)}k
              </div>
            </div>
          </div>

          <div className="charts-grid">
            <div className="card">
              <div className="card-title">Spend by Vendor (Active INR)</div>
              <div className="chart-box">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={metrics?.vendor_spend || []}
                    layout="vertical"
                    margin={{ top: 5, right: 20, left: 10, bottom: 5 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis type="number" stroke="#64748b" fontSize={11} />
                    <YAxis
                      type="category"
                      dataKey="vendor"
                      stroke="#94a3b8"
                      fontSize={11}
                      width={130}
                      tickFormatter={(v: string) => (v.length > 18 ? `${v.slice(0, 17)}…` : v)}
                    />
                    <Tooltip
                      contentStyle={TOOLTIP_STYLE}
                      formatter={(val: number) => [formatINR(val), 'Spend']}
                    />
                    <Bar dataKey="total" fill="#3b82f6" radius={[0, 5, 5, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <div className="card-title">Validation Failure &amp; Warning Breakdown</div>
              <div className="chart-box">
                {(metrics?.failure_reasons || []).length === 0 ? (
                  <div style={{ display: 'flex', height: '100%', alignItems: 'center', justifyContent: 'center', color: '#64748b', fontSize: 13 }}>
                    Zero compliance warnings or failures 🎉
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={metrics?.failure_reasons || []}
                      layout="vertical"
                      margin={{ top: 5, right: 20, left: 10, bottom: 5 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis type="number" allowDecimals={false} stroke="#64748b" fontSize={11} />
                      <YAxis
                        type="category"
                        dataKey="rule"
                        stroke="#94a3b8"
                        fontSize={11}
                        width={145}
                        tickFormatter={(v: string) => (v.length > 20 ? `${v.slice(0, 19)}…` : v)}
                      />
                      <Tooltip contentStyle={TOOLTIP_STYLE} />
                      <Bar dataKey="count" radius={[0, 5, 5, 0]}>
                        {(metrics?.failure_reasons || []).map((entry, idx) => (
                          <Cell key={idx} fill={entry.severity === 'FAIL' ? '#ef4444' : '#f59e0b'} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            </div>

            <div className="card">
              <div className="card-title">Document Status Split</div>
              <div className="chart-box">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={metrics?.status_split || []}
                      dataKey="count"
                      nameKey="status"
                      cx="50%"
                      cy="45%"
                      innerRadius={52}
                      outerRadius={80}
                      paddingAngle={3}
                    >
                      {(metrics?.status_split || []).map((entry, idx) => (
                        <Cell key={idx} fill={STATUS_COLORS[entry.status] || '#64748b'} />
                      ))}
                    </Pie>
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Legend
                      verticalAlign="bottom"
                      height={32}
                      formatter={(value: string) => {
                        const row = (metrics?.status_split || []).find((s) => s.status === value);
                        return `${value.replace('_', ' ')} (${row?.count ?? 0})`;
                      }}
                      wrapperStyle={{ fontSize: '12px', color: '#cbd5e1' }}
                    />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <div className="card-title">Monthly Invoice Trend</div>
              <div className="chart-box">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart
                    data={metrics?.monthly_trend || []}
                    margin={{ top: 10, right: 20, left: 10, bottom: 5 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="month" stroke="#94a3b8" fontSize={11} />
                    <YAxis stroke="#64748b" fontSize={11} />
                    <Tooltip
                      contentStyle={TOOLTIP_STYLE}
                      formatter={(val: number) => [formatINR(val), 'Total Value']}
                    />
                    <Line
                      type="monotone"
                      dataKey="total"
                      stroke="#10b981"
                      strokeWidth={2.5}
                      dot={{ r: 4, fill: '#10b981' }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="card">
            <div className="card-title">
              <span>Recent Processed Documents</span>
              <button className="btn btn-sm" onClick={onGoToQueue}>
                View Full Queue <ArrowRight size={13} />
              </button>
            </div>
            <div className="table-wrap" style={{ border: 'none' }}>
              <table>
                <thead>
                  <tr>
                    <th>Document</th>
                    <th>Vendor</th>
                    <th>Route</th>
                    <th>Status</th>
                    <th>Rules</th>
                    <th className="text-right">Grand Total</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {documents.slice(0, 6).map((d) => (
                    <tr key={d.id}>
                      <td>
                        <div style={{ fontWeight: 600 }}>{d.invoice_number || d.filename}</div>
                        <div className="text-muted" style={{ fontSize: 11 }}>{d.doc_type} • {d.filename}</div>
                      </td>
                      <td>
                        <div>{d.vendor_name || '—'}</div>
                        <div className="text-muted mono" style={{ fontSize: 11 }}>
                          {d.vendor_gstin || 'No GSTIN'} {d.vendor_state ? `• ${d.vendor_state}` : ''}
                        </div>
                      </td>
                      <td><RouteBadge route={d.doc_route} /></td>
                      <td><StatusBadge status={d.status} /></td>
                      <td className="mono" style={{ fontSize: 12 }}>
                        <span style={{ color: '#6ee7b7' }}>{d.pass_count}P</span>{' '}
                        <span style={{ color: '#fcd34d' }}>{d.warning_count}W</span>{' '}
                        <span style={{ color: '#fca5a5' }}>{d.fail_count}F</span>
                      </td>
                      <td className="text-right mono">{formatINR(d.grand_total, d.currency)}</td>
                      <td className="text-right">
                        <button className="btn btn-sm btn-primary" onClick={() => onOpenDoc(d.id)}>
                          Review
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
