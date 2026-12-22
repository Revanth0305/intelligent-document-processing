import { CheckCircle2, AlertTriangle, XCircle, Copy, Clock, ScanLine, FileText } from 'lucide-react';

export function StatusBadge({ status }: { status: string }) {
  const s = (status || '').toUpperCase();
  if (s === 'VERIFIED') {
    return (
      <span className="badge badge-verified">
        <CheckCircle2 size={12} /> Verified
      </span>
    );
  }
  if (s === 'NEEDS_REVIEW') {
    return (
      <span className="badge badge-needs_review">
        <AlertTriangle size={12} /> Needs Review
      </span>
    );
  }
  if (s === 'DUPLICATE') {
    return (
      <span className="badge badge-duplicate">
        <Copy size={12} /> Duplicate
      </span>
    );
  }
  if (s === 'REJECTED') {
    return (
      <span className="badge badge-rejected">
        <XCircle size={12} /> Rejected
      </span>
    );
  }
  return (
    <span className="badge badge-processing">
      <Clock size={12} /> {status}
    </span>
  );
}

export function SeverityBadge({ severity }: { severity: string }) {
  const s = (severity || '').toUpperCase();
  if (s === 'PASS') return <span className="badge badge-pass">PASS</span>;
  if (s === 'WARNING') return <span className="badge badge-warn">WARN</span>;
  return <span className="badge badge-fail">FAIL</span>;
}

export function RouteBadge({ route }: { route: string }) {
  const label =
    route === 'digital_pdf'
      ? 'Digital PDF'
      : route === 'scanned_pdf'
      ? 'Scanned PDF'
      : 'OpenCV Image';
  const Icon = route === 'digital_pdf' ? FileText : ScanLine;
  return (
    <span className="badge badge-route">
      <Icon size={11} /> {label}
    </span>
  );
}

export function ConfidenceLabel({ value }: { value: number | undefined }) {
  if (value === undefined || value === null || value === 0) {
    return <span className="field-conf conf-low">missing</span>;
  }
  const cls = value >= 85 ? 'conf-high' : value >= 60 ? 'conf-med' : 'conf-low';
  return <span className={`field-conf ${cls}`}>{value.toFixed(0)}%</span>;
}
