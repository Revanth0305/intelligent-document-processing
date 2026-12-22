from collections import Counter, defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Document, ValidationResult
from app.schemas import (
    DashboardMetricsOut,
    FailureReasonPoint,
    MonthlyTrendPoint,
    StatusSplitPoint,
    VendorSpendPoint,
)
from app.services.validator import parse_flexible_date

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/metrics", response_model=DashboardMetricsOut)
def get_dashboard_metrics(db: Session = Depends(get_db)):
    docs = db.query(Document).all()
    total = len(docs)

    if total == 0:
        return DashboardMetricsOut(
            total_processed=0,
            auto_pass_rate=0.0,
            needs_review_count=0,
            verified_count=0,
            duplicates_blocked=0,
            rejected_count=0,
            total_verified_value=0.0,
            total_pipeline_value=0.0,
            total_cgst=0.0,
            total_sgst=0.0,
            total_igst=0.0,
            total_gst=0.0,
            avg_confidence=0.0,
            avg_processing_ms=0.0,
            vendor_spend=[],
            failure_reasons=[],
            status_split=[],
            monthly_trend=[],
        )

    verified_docs = [d for d in docs if d.status == "VERIFIED"]
    needs_review_docs = [d for d in docs if d.status == "NEEDS_REVIEW"]
    duplicate_docs = [d for d in docs if d.status == "DUPLICATE"]
    rejected_docs = [d for d in docs if d.status == "REJECTED"]

    auto_passed = sum(1 for d in docs if d.fail_count == 0 and d.status != "DUPLICATE")
    auto_pass_rate = round(auto_passed / total * 100.0, 1)

    total_verified_value = round(sum(float(d.grand_total or 0) for d in verified_docs), 2)
    active_docs = [d for d in docs if d.status not in ("DUPLICATE", "REJECTED")]
    total_pipeline_value = round(sum(float(d.grand_total or 0) for d in active_docs), 2)

    total_cgst = round(sum(float(d.cgst or 0) for d in active_docs), 2)
    total_sgst = round(sum(float(d.sgst or 0) for d in active_docs), 2)
    total_igst = round(sum(float(d.igst or 0) for d in active_docs), 2)
    total_gst = round(total_cgst + total_sgst + total_igst, 2)

    avg_confidence = round(sum(float(d.overall_confidence or 0) for d in docs) / total, 1)
    avg_processing_ms = round(sum(int(d.processing_time_ms or 0) for d in docs) / total, 0)

    # Spend by vendor (exclude duplicates & rejected)
    vendor_totals: dict[str, dict] = defaultdict(lambda: {"total": 0.0, "count": 0})
    for d in active_docs:
        v = (d.vendor_name or "Unknown Vendor").strip()
        vendor_totals[v]["total"] += float(d.grand_total or 0)
        vendor_totals[v]["count"] += 1
    vendor_spend = [
        VendorSpendPoint(vendor=v, total=round(info["total"], 2), count=info["count"])
        for v, info in sorted(vendor_totals.items(), key=lambda x: x[1]["total"], reverse=True)[:8]
    ]

    # Validation failure & warning breakdown
    rules = (
        db.query(ValidationResult)
        .filter(ValidationResult.severity.in_(["FAIL", "WARNING"]))
        .all()
    )
    rule_counter: Counter[tuple[str, str]] = Counter((r.title, r.severity) for r in rules)
    failure_reasons = [
        FailureReasonPoint(rule=title, severity=sev, count=cnt)
        for (title, sev), cnt in rule_counter.most_common(8)
    ]

    # Status split
    status_counter = Counter(d.status for d in docs)
    status_split = [
        StatusSplitPoint(status=s, count=status_counter[s])
        for s in ("VERIFIED", "NEEDS_REVIEW", "DUPLICATE", "REJECTED", "PROCESSING")
        if status_counter[s] > 0
    ]

    # Monthly trend
    month_totals: dict[str, dict] = defaultdict(lambda: {"total": 0.0, "count": 0})
    for d in active_docs:
        parsed = parse_flexible_date(d.invoice_date)
        key = parsed.strftime("%Y-%m") if parsed else d.created_at.strftime("%Y-%m")
        month_totals[key]["total"] += float(d.grand_total or 0)
        month_totals[key]["count"] += 1
    monthly_trend = [
        MonthlyTrendPoint(month=m, total=round(info["total"], 2), count=info["count"])
        for m, info in sorted(month_totals.items())
    ]

    return DashboardMetricsOut(
        total_processed=total,
        auto_pass_rate=auto_pass_rate,
        needs_review_count=len(needs_review_docs),
        verified_count=len(verified_docs),
        duplicates_blocked=len(duplicate_docs),
        rejected_count=len(rejected_docs),
        total_verified_value=total_verified_value,
        total_pipeline_value=total_pipeline_value,
        total_cgst=total_cgst,
        total_sgst=total_sgst,
        total_igst=total_igst,
        total_gst=total_gst,
        avg_confidence=avg_confidence,
        avg_processing_ms=avg_processing_ms,
        vendor_spend=vendor_spend,
        failure_reasons=failure_reasons,
        status_split=status_split,
        monthly_trend=monthly_trend,
    )
