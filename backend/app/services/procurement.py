from datetime import date, timedelta
import math
from typing import Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.domain import (
    FacilityMedicinePolicy,
    Medicine,
    TransferProposal,
    TransferStatus,
)
from app.schemas.schemas import ProcurementRecommendationRead
from app.services.stockout import get_stockout_alerts


def get_procurement_recommendations(
    db: Session,
    facility_id: Optional[int] = None,
    medicine_id: Optional[int] = None,
    planning_horizon_days: Optional[int] = None,
    include_proposed_transfers: bool = True,
    ref_date: Optional[date] = None,
) -> List[ProcurementRecommendationRead]:
    """
    Calculate procurement recommendations:
    Required Quantity = Target Stock Requirement - Available Projected Supply
    Accounts for usable stock, pending POs, confirmed incoming transfers,
    and optionally proposed transfers (to avoid ordering what redistribution can safely fulfill).
    """
    today = ref_date or date.today()
    alerts = get_stockout_alerts(
        db=db,
        facility_id=facility_id,
        medicine_id=medicine_id,
        include_low=True,
        ref_date=today,
    )

    medicines = {m.id: m for m in db.scalars(select(Medicine)).all()}
    policies: Dict[Tuple[int, int], FacilityMedicinePolicy] = {
        (p.facility_id, p.medicine_id): p
        for p in db.scalars(select(FacilityMedicinePolicy)).all()
    }

    # Proposed incoming transfers (not yet approved) can optionally offset immediate orders
    proposed_in_map: Dict[Tuple[int, int], int] = {}
    if include_proposed_transfers:
        proposed = db.scalars(
            select(TransferProposal).where(TransferProposal.status == TransferStatus.PROPOSED.value)
        ).all()
        for tr in proposed:
            key = (tr.destination_facility_id, tr.medicine_id)
            proposed_in_map[key] = proposed_in_map.get(key, 0) + tr.recommended_quantity

    recommendations: List[ProcurementRecommendationRead] = []

    for a in alerts:
        med = medicines.get(a.medicine_id)
        if not med:
            continue
        policy = policies.get((a.facility_id, a.medicine_id))
        horizon = planning_horizon_days or (policy.target_coverage_days if policy else 21)
        moq = policy.min_order_quantity if policy else 10

        forecasted_horizon_demand = round(a.forecast_daily_consumption * horizon, 2)
        target_stock_requirement = forecasted_horizon_demand + a.safety_stock

        # Available projected supply = usable stock + pending POs + confirmed incoming transfers
        # (never counts expired stock and never double-counts completed transfers)
        confirmed_supply = a.usable_stock + a.pending_po_quantity + a.confirmed_incoming_transfer
        proposed_in = proposed_in_map.get((a.facility_id, a.medicine_id), 0)

        # Trigger procurement if projected supply <= ROP or cannot sustain planning horizon + safety stock
        net_projected_with_proposed = confirmed_supply + proposed_in

        if confirmed_supply > a.reorder_point and net_projected_with_proposed >= target_stock_requirement:
            continue

        raw_required = max(0.0, target_stock_requirement - net_projected_with_proposed)
        if raw_required <= 0:
            # If proposed transfer only bridges lead-time (not safety buffer), still check safety buffer gap!
            lead_time_gap = max(0.0, (a.forecast_daily_consumption * a.supplier_lead_time_days + a.safety_stock) - net_projected_with_proposed)
            if lead_time_gap <= 0:
                continue
            raw_required = lead_time_gap

        rec_qty = max(moq, math.ceil(raw_required))

        # Suggest ordering early enough so delivery arrives before stockout
        if a.days_of_stock is not None:
            days_until_order = max(0, math.floor(a.days_of_stock) - a.supplier_lead_time_days)
            suggested_date = today + timedelta(days=days_until_order)
        else:
            suggested_date = today

        if a.risk_level == "Critical" or (a.days_of_stock is not None and a.days_of_stock < a.supplier_lead_time_days):
            priority = "Urgent"
        elif a.risk_level == "High":
            priority = "High"
        else:
            priority = "Standard"

        explanation = (
            f"{a.facility_name} requires {rec_qty} units of {a.medicine_name} {a.strength} "
            f"(MOQ: {moq}, {horizon}-day demand: {forecasted_horizon_demand:.1f} + safety stock: {a.safety_stock} "
            f"= {target_stock_requirement:.1f} target). Available projected supply is {confirmed_supply} units"
        )
        if proposed_in > 0:
            explanation += f" plus {proposed_in} unit(s) in proposed redistribution."
        else:
            explanation += "."

        recommendations.append(
            ProcurementRecommendationRead(
                id=f"proc-{a.facility_id}-{a.medicine_id}",
                facility_id=a.facility_id,
                facility_name=a.facility_name,
                medicine_id=a.medicine_id,
                medicine_name=a.medicine_name,
                strength=a.strength,
                dosage_form=a.dosage_form,
                current_usable_stock=a.usable_stock,
                pending_po_quantity=a.pending_po_quantity,
                confirmed_incoming_transfer=a.confirmed_incoming_transfer,
                forecasted_requirement=forecasted_horizon_demand,
                safety_stock=a.safety_stock,
                reorder_point=a.reorder_point,
                recommended_quantity=rec_qty,
                supplier_lead_time_days=a.supplier_lead_time_days,
                min_order_quantity=moq,
                suggested_procurement_date=suggested_date,
                estimated_cost=round(rec_qty * med.unit_cost, 2),
                priority=priority,
                explanation=explanation,
            )
        )

    prio_rank = {"Urgent": 0, "High": 1, "Standard": 2}
    recommendations.sort(key=lambda r: (prio_rank.get(r.priority, 9), -r.recommended_quantity))
    return recommendations
