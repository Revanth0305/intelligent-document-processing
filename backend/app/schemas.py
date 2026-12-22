from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


DocStatus = Literal["PROCESSING", "NEEDS_REVIEW", "VERIFIED", "DUPLICATE", "REJECTED"]
DocType = Literal["INVOICE", "PURCHASE_ORDER"]
ValidationSeverity = Literal["PASS", "WARNING", "FAIL"]


class LineItemBase(BaseModel):
    line_order: int = 0
    description: str = ""
    hsn_sac: Optional[str] = None
    quantity: float = 1.0
    unit_price: float = 0.0
    tax_percent: float = 0.0
    line_amount: float = 0.0
    confidence: float = 90.0


class LineItemOut(LineItemBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    document_id: int


class ValidationResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    rule_code: str
    category: str
    severity: ValidationSeverity
    field_name: Optional[str] = None
    title: str
    message: str
    hint: Optional[str] = None


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    actor: str
    action: str
    field_name: Optional[str] = None
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    note: Optional[str] = None
    created_at: datetime


class DuplicateMatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    document_id: int
    matched_document_id: int
    match_layer: str
    similarity_score: float
    reason: str
    resolved: bool
    resolution: Optional[str] = None
    matched_filename: Optional[str] = None
    matched_invoice_number: Optional[str] = None
    matched_vendor_name: Optional[str] = None
    matched_vendor_gstin: Optional[str] = None
    matched_invoice_date: Optional[str] = None
    matched_grand_total: Optional[float] = None
    matched_status: Optional[str] = None


class DocumentSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    filename: str
    mime_type: str
    page_count: int
    status: str
    doc_route: str
    ocr_engine: str
    overall_confidence: float
    processing_time_ms: int
    is_demo: bool
    demo_tag: Optional[str] = None
    doc_type: str
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    due_date: Optional[str] = None
    vendor_name: Optional[str] = None
    vendor_gstin: Optional[str] = None
    vendor_state: Optional[str] = None
    po_reference: Optional[str] = None
    currency: str
    subtotal: Optional[float] = None
    cgst: Optional[float] = None
    sgst: Optional[float] = None
    igst: Optional[float] = None
    grand_total: Optional[float] = None
    pass_count: int
    warning_count: int
    fail_count: int
    duplicate_of_id: Optional[int] = None
    matched_po_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime


class DocumentDetailOut(DocumentSummaryOut):
    file_size_bytes: int
    file_hash: str
    raw_text: str
    preprocessing_meta: dict[str, Any] = Field(default_factory=dict)
    field_confidences: dict[str, float] = Field(default_factory=dict)
    processing_logs: list[str] = Field(default_factory=list)
    has_original_preview: bool = False
    has_processed_preview: bool = False
    buyer_name: Optional[str] = None
    buyer_gstin: Optional[str] = None
    buyer_state: Optional[str] = None
    place_of_supply: Optional[str] = None
    payment_terms: Optional[str] = None
    discount: Optional[float] = None
    round_off: Optional[float] = None
    duplicate_override: bool = False
    reviewer_notes: Optional[str] = None
    line_items: list[LineItemOut] = Field(default_factory=list)
    validations: list[ValidationResultOut] = Field(default_factory=list)
    audit_logs: list[AuditLogOut] = Field(default_factory=list)
    duplicate_matches: list[DuplicateMatchOut] = Field(default_factory=list)


class DocumentUpdateRequest(BaseModel):
    doc_type: Optional[DocType] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    due_date: Optional[str] = None
    vendor_name: Optional[str] = None
    vendor_gstin: Optional[str] = None
    buyer_name: Optional[str] = None
    buyer_gstin: Optional[str] = None
    place_of_supply: Optional[str] = None
    po_reference: Optional[str] = None
    payment_terms: Optional[str] = None
    currency: Optional[str] = None
    subtotal: Optional[float] = None
    cgst: Optional[float] = None
    sgst: Optional[float] = None
    igst: Optional[float] = None
    discount: Optional[float] = None
    round_off: Optional[float] = None
    grand_total: Optional[float] = None
    reviewer_notes: Optional[str] = None
    line_items: Optional[list[LineItemBase]] = None
    actor: str = "reviewer"


class DocumentStatusRequest(BaseModel):
    status: DocStatus
    note: Optional[str] = None
    actor: str = "reviewer"


class DuplicateActionRequest(BaseModel):
    action: Literal["CONFIRM_DUPLICATE", "ALLOW_OVERRIDE"]
    note: Optional[str] = None
    actor: str = "reviewer"


class BatchUploadResponse(BaseModel):
    uploaded_count: int
    documents: list[DocumentDetailOut]
    errors: list[dict[str, str]] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    database: str
    tesseract_available: bool
    tesseract_version: Optional[str] = None
    opencv_version: str
    pdfium_available: bool
    ai_fallback_enabled: bool
    ai_fallback_provider: Optional[str] = None


class VendorSpendPoint(BaseModel):
    vendor: str
    total: float
    count: int


class FailureReasonPoint(BaseModel):
    rule: str
    count: int
    severity: str


class StatusSplitPoint(BaseModel):
    status: str
    count: int


class MonthlyTrendPoint(BaseModel):
    month: str
    total: float
    count: int


class DashboardMetricsOut(BaseModel):
    total_processed: int
    auto_pass_rate: float
    needs_review_count: int
    verified_count: int
    duplicates_blocked: int
    rejected_count: int
    total_verified_value: float
    total_pipeline_value: float
    total_cgst: float
    total_sgst: float
    total_igst: float
    total_gst: float
    avg_confidence: float
    avg_processing_ms: float
    vendor_spend: list[VendorSpendPoint]
    failure_reasons: list[FailureReasonPoint]
    status_split: list[StatusSplitPoint]
    monthly_trend: list[MonthlyTrendPoint]
