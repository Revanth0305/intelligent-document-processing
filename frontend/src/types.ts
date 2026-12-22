export type DocStatus = 'PROCESSING' | 'NEEDS_REVIEW' | 'VERIFIED' | 'DUPLICATE' | 'REJECTED';
export type DocType = 'INVOICE' | 'PURCHASE_ORDER';
export type ValidationSeverity = 'PASS' | 'WARNING' | 'FAIL';

export interface LineItem {
  id?: number;
  document_id?: number;
  line_order: number;
  description: string;
  hsn_sac: string | null;
  quantity: number;
  unit_price: number;
  tax_percent: number;
  line_amount: number;
  confidence: number;
}

export interface ValidationResult {
  id: number;
  rule_code: string;
  category: string;
  severity: ValidationSeverity;
  field_name: string | null;
  title: string;
  message: string;
  hint: string | null;
}

export interface AuditLog {
  id: number;
  actor: string;
  action: string;
  field_name: string | null;
  old_value: string | null;
  new_value: string | null;
  note: string | null;
  created_at: string;
}

export interface DuplicateMatch {
  id: number;
  document_id: number;
  matched_document_id: number;
  match_layer: string;
  similarity_score: number;
  reason: string;
  resolved: boolean;
  resolution: string | null;
  matched_filename: string | null;
  matched_invoice_number: string | null;
  matched_vendor_name: string | null;
  matched_vendor_gstin: string | null;
  matched_invoice_date: string | null;
  matched_grand_total: number | null;
  matched_status: string | null;
}

export interface DocumentSummary {
  id: number;
  filename: string;
  mime_type: string;
  page_count: number;
  status: DocStatus;
  doc_route: string;
  ocr_engine: string;
  overall_confidence: number;
  processing_time_ms: number;
  is_demo: boolean;
  demo_tag: string | null;
  doc_type: DocType;
  invoice_number: string | null;
  invoice_date: string | null;
  due_date: string | null;
  vendor_name: string | null;
  vendor_gstin: string | null;
  vendor_state: string | null;
  po_reference: string | null;
  currency: string;
  subtotal: number | null;
  cgst: number | null;
  sgst: number | null;
  igst: number | null;
  grand_total: number | null;
  pass_count: number;
  warning_count: number;
  fail_count: number;
  duplicate_of_id: number | null;
  matched_po_id: number | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentDetail extends DocumentSummary {
  file_size_bytes: number;
  file_hash: string;
  raw_text: string;
  preprocessing_meta: {
    width?: number;
    height?: number;
    skew_angle_deg?: number;
    deskew_applied?: boolean;
    contrast_before?: number;
    contrast_after?: number;
    steps?: string[];
    preprocess_time_ms?: number;
  };
  field_confidences: Record<string, number>;
  processing_logs: string[];
  has_original_preview: boolean;
  has_processed_preview: boolean;
  buyer_name: string | null;
  buyer_gstin: string | null;
  buyer_state: string | null;
  place_of_supply: string | null;
  payment_terms: string | null;
  discount: number | null;
  round_off: number | null;
  duplicate_override: boolean;
  reviewer_notes: string | null;
  line_items: LineItem[];
  validations: ValidationResult[];
  audit_logs: AuditLog[];
  duplicate_matches: DuplicateMatch[];
}

export interface HealthResponse {
  status: string;
  app_name: string;
  version: string;
  database: string;
  tesseract_available: boolean;
  tesseract_version: string | null;
  opencv_version: string;
  pdfium_available: boolean;
  ai_fallback_enabled: boolean;
  ai_fallback_provider: string | null;
}

export interface DashboardMetrics {
  total_processed: number;
  auto_pass_rate: number;
  needs_review_count: number;
  verified_count: number;
  duplicates_blocked: number;
  rejected_count: number;
  total_verified_value: number;
  total_pipeline_value: number;
  total_cgst: number;
  total_sgst: number;
  total_igst: number;
  total_gst: number;
  avg_confidence: number;
  avg_processing_ms: number;
  vendor_spend: Array<{ vendor: string; total: number; count: number }>;
  failure_reasons: Array<{ rule: string; count: number; severity: string }>;
  status_split: Array<{ status: string; count: number }>;
  monthly_trend: Array<{ month: string; total: number; count: number }>;
}

export interface BatchUploadResponse {
  uploaded_count: number;
  documents: DocumentDetail[];
  errors: Array<{ filename: string; error: string }>;
}
