from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), nullable=False, unique=True)
    mime_type = Column(String(100), nullable=False)
    file_size_bytes = Column(Integer, nullable=False, default=0)
    file_hash = Column(String(64), nullable=False, index=True)
    page_count = Column(Integer, nullable=False, default=1)

    # Processing & OCR metadata
    status = Column(String(32), nullable=False, default="PROCESSING", index=True)
    # PROCESSING | NEEDS_REVIEW | VERIFIED | DUPLICATE | REJECTED
    doc_route = Column(String(32), nullable=False, default="digital_pdf")
    # digital_pdf | scanned_pdf | scanned_image
    ocr_engine = Column(String(120), nullable=False, default="pdfplumber")
    overall_confidence = Column(Float, nullable=False, default=0.0)
    raw_text = Column(Text, nullable=False, default="")
    preprocessing_meta = Column(JSON, nullable=False, default=dict)
    field_confidences = Column(JSON, nullable=False, default=dict)
    processing_logs = Column(JSON, nullable=False, default=list)
    preview_original_paths = Column(JSON, nullable=False, default=list)
    preview_processed_paths = Column(JSON, nullable=False, default=list)
    processing_time_ms = Column(Integer, nullable=False, default=0)
    is_demo = Column(Boolean, nullable=False, default=False)
    demo_tag = Column(String(64), nullable=True)

    # Structured header fields
    doc_type = Column(String(32), nullable=False, default="INVOICE", index=True)
    # INVOICE | PURCHASE_ORDER
    invoice_number = Column(String(100), nullable=True, index=True)
    invoice_date = Column(String(32), nullable=True)
    due_date = Column(String(32), nullable=True)
    vendor_name = Column(String(255), nullable=True, index=True)
    vendor_gstin = Column(String(32), nullable=True, index=True)
    vendor_state = Column(String(64), nullable=True)
    buyer_name = Column(String(255), nullable=True)
    buyer_gstin = Column(String(32), nullable=True)
    buyer_state = Column(String(64), nullable=True)
    place_of_supply = Column(String(100), nullable=True)
    po_reference = Column(String(100), nullable=True, index=True)
    payment_terms = Column(String(100), nullable=True)
    currency = Column(String(10), nullable=False, default="INR")

    # Structured totals
    subtotal = Column(Float, nullable=True)
    cgst = Column(Float, nullable=True)
    sgst = Column(Float, nullable=True)
    igst = Column(Float, nullable=True)
    discount = Column(Float, nullable=True)
    round_off = Column(Float, nullable=True)
    grand_total = Column(Float, nullable=True)

    # Summary counts
    pass_count = Column(Integer, nullable=False, default=0)
    warning_count = Column(Integer, nullable=False, default=0)
    fail_count = Column(Integer, nullable=False, default=0)
    duplicate_of_id = Column(Integer, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    duplicate_override = Column(Boolean, nullable=False, default=False)
    matched_po_id = Column(Integer, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    reviewer_notes = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    line_items = relationship(
        "LineItem", back_populates="document", cascade="all, delete-orphan", order_by="LineItem.line_order"
    )
    validations = relationship(
        "ValidationResult", back_populates="document", cascade="all, delete-orphan", order_by="ValidationResult.id"
    )
    audit_logs = relationship(
        "AuditLog", back_populates="document", cascade="all, delete-orphan", order_by="AuditLog.created_at.desc()"
    )
    duplicate_matches = relationship(
        "DuplicateMatch",
        foreign_keys="DuplicateMatch.document_id",
        back_populates="document",
        cascade="all, delete-orphan",
    )


class LineItem(Base):
    __tablename__ = "line_items"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    line_order = Column(Integer, nullable=False, default=0)
    description = Column(String(500), nullable=False, default="")
    hsn_sac = Column(String(32), nullable=True)
    quantity = Column(Float, nullable=False, default=1.0)
    unit_price = Column(Float, nullable=False, default=0.0)
    tax_percent = Column(Float, nullable=False, default=0.0)
    line_amount = Column(Float, nullable=False, default=0.0)
    confidence = Column(Float, nullable=False, default=90.0)

    document = relationship("Document", back_populates="line_items")


class ValidationResult(Base):
    __tablename__ = "validation_results"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    rule_code = Column(String(64), nullable=False)
    category = Column(String(32), nullable=False)  # GSTIN | MATH | DATE | DUPLICATE | PO_MATCH | QUALITY
    severity = Column(String(16), nullable=False)  # PASS | WARNING | FAIL
    field_name = Column(String(64), nullable=True)
    title = Column(String(160), nullable=False)
    message = Column(Text, nullable=False)
    hint = Column(Text, nullable=True)

    document = relationship("Document", back_populates="validations")


class DuplicateMatch(Base):
    __tablename__ = "duplicate_matches"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    matched_document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    match_layer = Column(String(32), nullable=False)  # FILE_HASH | BUSINESS_KEY | FUZZY_NEAR
    similarity_score = Column(Float, nullable=False, default=100.0)
    reason = Column(Text, nullable=False)
    resolved = Column(Boolean, nullable=False, default=False)
    resolution = Column(String(32), nullable=True)  # CONFIRMED_DUPLICATE | OVERRIDDEN
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    document = relationship("Document", foreign_keys=[document_id], back_populates="duplicate_matches")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    actor = Column(String(64), nullable=False, default="reviewer")
    action = Column(String(64), nullable=False)  # CREATED | FIELD_EDIT | LINE_EDIT | STATUS_CHANGE | DUPLICATE_ACTION
    field_name = Column(String(100), nullable=True)
    old_value = Column(Text, nullable=True)
    new_value = Column(Text, nullable=True)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    document = relationship("Document", back_populates="audit_logs")
