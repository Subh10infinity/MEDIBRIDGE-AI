from datetime import date
from typing import Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.cache import intelligence_cache
from app.models.domain import (
    BatchStatus,
    Facility,
    FacilityMedicinePolicy,
    InventoryBatch,
    Medicine,
    TransferProposal,
    TransferStatus,
)
from app.schemas.schemas import DashboardInsightsResponse, InsightItemRead
from app.services.expiry import get_expiry_risks
from app.services.procurement import get_procurement_recommendations
from app.services.redistribution import list_transfer_proposals
from app.services.stockout import get_stockout_alerts


def _build_insights(
    db: Session,
    ref_date: Optional[date] = None,
    all_alerts: Optional[List] = None,
    expiry_risks: Optional[List] = None,
    proposals: Optional[List] = None,
    procurements: Optional[List] = None,
) -> List[InsightItemRead]:
    """
    Generate structured, mathematically grounded AI decision explanations
    from live stockout, expiry, redistribution, and procurement engines.
    Never invents numbers; all metrics originate from verified calculations.
    """
    today = ref_date or date.today()
    all_alerts = all_alerts if all_alerts is not None else get_stockout_alerts(db, include_low=True, ref_date=today)
    alerts = [a for a in all_alerts if a.risk_level != "Low"]
    expiry_risks = expiry_risks if expiry_risks is not None else get_expiry_risks(db, only_at_risk=True, ref_date=today)
    proposals = proposals if proposals is not None else list_transfer_proposals(db, ref_date=today)
    procurements = procurements if procurements is not None else get_procurement_recommendations(db, ref_date=today)

    alert_by_pair = {(a.facility_id, a.medicine_id): a for a in all_alerts}
    proposals_by_dest_med: Dict[tuple, List] = {}
    for p in proposals:
        if p.status in {TransferStatus.PROPOSED.value, TransferStatus.APPROVED.value, TransferStatus.IN_TRANSIT.value}:
            proposals_by_dest_med.setdefault((p.destination_facility_id, p.medicine_id), []).append(p)

    insights: List[InsightItemRead] = []

    # 1. Stockout & Redistribution Insights
    for a in alerts[:25]:
        matching_proposals = proposals_by_dest_med.get((a.facility_id, a.medicine_id), [])
        # Identify peer facilities for same medicine to explain donor selection / rejection
        peers = [p for p in all_alerts if p.medicine_id == a.medicine_id and p.facility_id != a.facility_id]
        rejected_notes: List[str] = []
        for peer in peers[:4]:
            if any(mp.source_facility_id == peer.facility_id for mp in matching_proposals):
                continue
            retained_req = peer.safety_stock + int(round(peer.forecast_daily_consumption * peer.supplier_lead_time_days))
            surplus = peer.usable_stock - retained_req
            if surplus <= 0:
                rejected_notes.append(
                    f"{peer.facility_name} rejected as donor: usable stock ({peer.usable_stock}) does not exceed "
                    f"safety + lead-time buffer ({retained_req} units)."
                )

        if matching_proposals:
            top_p = matching_proposals[0]
            dos_str = f"{a.days_of_stock:.2f}" if a.days_of_stock is not None else "N/A"
            summary = (
                f"{a.facility_name} is at {a.risk_level} risk of a {a.medicine_name} {a.strength} shortage "
                f"because usable inventory ({a.usable_stock} units) covers approximately {dos_str} days "
                f"at {a.forecast_daily_consumption:.2f} units/day, while supplier replenishment requires "
                f"{a.supplier_lead_time_days} days. {top_p.source_facility_name} has transferable surplus stock. "
                f"A transfer of {top_p.recommended_quantity} units is recommended ({top_p.distance_km} km, "
                f"~{top_p.estimated_transport_hours} hrs), bringing {a.facility_name} to "
                f"{top_p.expected_destination_stock_after} units."
            )
            next_action = f"Review and approve transfer proposal {top_p.proposal_code} from {top_p.source_facility_name}."
            constraints = [
                f"Donor post-transfer stock ({top_p.expected_source_stock_after}) >= safety buffer",
                f"Batch expiry validated beyond delivery ({top_p.estimated_delivery_date.isoformat()})",
                f"Transport time ({top_p.estimated_transport_hours} hrs) faster than {a.supplier_lead_time_days}-day procurement",
            ]
            affected = [a.facility_name, top_p.source_facility_name]
        else:
            dos_str = f"{a.days_of_stock:.2f}" if a.days_of_stock is not None else "N/A"
            summary = (
                f"{a.facility_name} is at {a.risk_level} risk for {a.medicine_name} {a.strength} "
                f"({a.usable_stock} units; {dos_str} days coverage vs {a.supplier_lead_time_days}-day lead time; "
                f"ROP = {a.reorder_point:.1f}). No feasible peer facility has sufficient surplus above safety stock."
            )
            next_action = "Issue expedited purchase order via Procurement Planner."
            constraints = [
                "No peer facility holds surplus above safety stock + lead-time demand",
                f"Reorder point ({a.reorder_point:.1f} units) breached",
            ]
            affected = [a.facility_name]

        insights.append(
            InsightItemRead(
                recommendation_id=a.id,
                category="Stockout & Redistribution",
                severity=a.risk_level,
                title=f"{a.risk_level} Shortage Risk: {a.medicine_name} {a.strength} at {a.facility_name}",
                affected_facilities=affected,
                medicine_label=f"{a.medicine_name} {a.strength} ({a.dosage_form})",
                summary=summary,
                calculations={
                    "usable_stock": a.usable_stock,
                    "forecast_daily_consumption": a.forecast_daily_consumption,
                    "days_of_stock": a.days_of_stock,
                    "reorder_point": a.reorder_point,
                    "safety_stock": a.safety_stock,
                    "supplier_lead_time_days": a.supplier_lead_time_days,
                },
                constraints_checked=constraints,
                rejected_alternatives=rejected_notes or ["No alternative donors evaluated as superior."],
                next_action=next_action,
            )
        )

    # 2. Expiry Risk Insights
    for e in expiry_risks[:15]:
        insights.append(
            InsightItemRead(
                recommendation_id=f"expiry-{e.batch_id}",
                category="Expiry Intelligence",
                severity=e.risk_level,
                title=f"Expiry Risk ({e.estimated_units_at_risk} units): {e.medicine_name} Batch {e.batch_number}",
                affected_facilities=[e.facility_name],
                medicine_label=f"{e.medicine_name} {e.strength} ({e.dosage_form})",
                summary=e.explanation,
                calculations={
                    "batch_quantity": e.available_quantity,
                    "days_until_expiry": e.days_until_expiry,
                    "expected_consumption_before_expiry": e.expected_consumption_before_expiry,
                    "estimated_units_at_risk": e.estimated_units_at_risk,
                    "potential_wastage_value": e.potential_wastage_value,
                },
                constraints_checked=[
                    "FEFO consumption order applied across all facility batches",
                    "Expired batches blocked from transfer",
                ],
                rejected_alternatives=[],
                next_action=e.recommended_action,
            )
        )

    # 3. Procurement Insights
    for pr in procurements[:10]:
        insights.append(
            InsightItemRead(
                recommendation_id=pr.id,
                category="Procurement Planning",
                severity="High" if pr.priority == "Urgent" else pr.priority,
                title=f"Procurement Needed ({pr.recommended_quantity} units): {pr.medicine_name} at {pr.facility_name}",
                affected_facilities=[pr.facility_name],
                medicine_label=f"{pr.medicine_name} {pr.strength} ({pr.dosage_form})",
                summary=pr.explanation,
                calculations={
                    "current_usable_stock": pr.current_usable_stock,
                    "pending_po_quantity": pr.pending_po_quantity,
                    "confirmed_incoming_transfer": pr.confirmed_incoming_transfer,
                    "forecasted_requirement": pr.forecasted_requirement,
                    "recommended_quantity": pr.recommended_quantity,
                    "estimated_cost": pr.estimated_cost,
                },
                constraints_checked=[
                    f"Minimum order quantity ({pr.min_order_quantity}) respected",
                    "Confirmed incoming transfers & pending POs deducted to prevent duplicate orders",
                ],
                rejected_alternatives=[],
                next_action=f"Schedule purchase order of {pr.recommended_quantity} units by {pr.suggested_procurement_date.isoformat()}.",
            )
        )

    return insights


def get_dashboard_insights(db: Session, ref_date: Optional[date] = None) -> DashboardInsightsResponse:
    """Compute executive dashboard KPIs and top grounded insights."""
    today = ref_date or date.today()
    cache_key = f"dashboard_insights:{today.isoformat()}"
    cached = intelligence_cache.get(cache_key)
    if cached is not None:
        return cached

    total_facilities = db.scalar(select(func.count(Facility.id))) or 0
    total_medicines = db.scalar(select(func.count(Medicine.id))) or 0
    total_batches = db.scalar(
        select(func.count(InventoryBatch.id)).where(InventoryBatch.available_quantity > 0)
    ) or 0

    all_alerts = get_stockout_alerts(db, include_low=True, ref_date=today)
    critical_count = sum(1 for a in all_alerts if a.risk_level == "Critical")
    high_count = sum(1 for a in all_alerts if a.risk_level == "High")
    medium_count = sum(1 for a in all_alerts if a.risk_level == "Medium")
    low_count = sum(1 for a in all_alerts if a.risk_level == "Low")

    expiry_risks = get_expiry_risks(db, only_at_risk=True, ref_date=today)
    all_proposals = list_transfer_proposals(db, ref_date=today)
    proposed_count = sum(1 for p in all_proposals if p.status == TransferStatus.PROPOSED.value)
    procurements = get_procurement_recommendations(db, ref_date=today)

    total_tracked_pairs = max(1, len(all_alerts))
    penalty = (critical_count * 2.5 + high_count * 1.4 + medium_count * 0.5) / total_tracked_pairs * 40.0
    health_score = round(max(10.0, min(100.0, 100.0 - penalty)), 1)

    insights = _build_insights(
        db,
        ref_date=today,
        all_alerts=all_alerts,
        expiry_risks=expiry_risks,
        proposals=all_proposals,
        procurements=procurements,
    )
    non_low_alerts = [a for a in all_alerts if a.risk_level != "Low"]

    res = DashboardInsightsResponse(
        total_facilities=total_facilities,
        total_medicines=total_medicines,
        total_batches=total_batches,
        critical_stockout_alerts=critical_count,
        high_risk_medicines=high_count,
        expiry_risk_batches=len(expiry_risks),
        pending_transfer_proposals=proposed_count,
        procurement_recommendations_count=len(procurements),
        network_health_score=health_score,
        risk_breakdown={
            "Critical": critical_count,
            "High": high_count,
            "Medium": medium_count,
            "Low": low_count,
        },
        recent_alerts=non_low_alerts[:8],
        top_insights=insights[:30],
        is_simulated_data=True,
    )
    intelligence_cache.set(cache_key, res)
    return res


def get_insight_by_id(
    db: Session,
    recommendation_id: str,
    ref_date: Optional[date] = None,
) -> Optional[InsightItemRead]:
    """Retrieve a detailed grounded explanation for a specific recommendation ID."""
    insights = _build_insights(db, ref_date=ref_date)
    for item in insights:
        if item.recommendation_id == recommendation_id:
            return item
    return None
