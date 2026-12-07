from datetime import date, timedelta
import math
from typing import Dict, List, Optional, Tuple

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.domain import (
    BatchStatus,
    Facility,
    FacilityMedicinePolicy,
    InventoryBatch,
    Medicine,
    PurchaseOrder,
    PurchaseOrderStatus,
    TransferProposal,
    TransferStatus,
)
from app.schemas.schemas import StockoutAlertRead
from app.services.forecasting import compute_forecast, preload_daily_series_map

_RISK_ORDER = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}


def _classify_risk(
    usable_stock: int,
    days_of_stock: Optional[float],
    reorder_point: float,
    safety_stock: int,
    lead_time_days: int,
    can_arrive_in_time: bool,
    forecast_daily: float,
) -> str:
    settings = get_settings()

    if usable_stock <= 0:
        if forecast_daily > 0 or safety_stock > 0:
            return "Critical"
        return "Low"

    if days_of_stock is None:
        # Zero consumption recorded
        if usable_stock < safety_stock:
            return "Medium"
        return "Low"

    if days_of_stock <= settings.RISK_CRITICAL_DAYS or (
        days_of_stock < lead_time_days and not can_arrive_in_time
    ):
        return "Critical"

    if days_of_stock <= settings.RISK_HIGH_DAYS or usable_stock < safety_stock:
        return "High"

    if days_of_stock <= settings.RISK_MEDIUM_DAYS or usable_stock <= reorder_point:
        return "Medium"

    return "Low"


def evaluate_stockout_for_pair(
    db: Session,
    facility_id: int,
    medicine_id: int,
    ref_date: Optional[date] = None,
) -> Optional[StockoutAlertRead]:
    """Evaluate stockout intelligence for a single (facility, medicine) pair."""
    alerts = get_stockout_alerts(
        db=db,
        facility_id=facility_id,
        medicine_id=medicine_id,
        include_low=True,
        ref_date=ref_date,
    )
    return alerts[0] if alerts else None


def get_stockout_alerts(
    db: Session,
    facility_id: Optional[int] = None,
    medicine_id: Optional[int] = None,
    include_low: bool = False,
    ref_date: Optional[date] = None,
) -> List[StockoutAlertRead]:
    """Compute real-time predictive stockout alerts across facilities and medicines."""
    today = ref_date or date.today()

    facilities = {f.id: f for f in db.scalars(select(Facility)).all()}
    medicines = {m.id: m for m in db.scalars(select(Medicine)).all()}

    policy_stmt = select(FacilityMedicinePolicy)
    if facility_id is not None:
        policy_stmt = policy_stmt.where(FacilityMedicinePolicy.facility_id == facility_id)
    if medicine_id is not None:
        policy_stmt = policy_stmt.where(FacilityMedicinePolicy.medicine_id == medicine_id)
    policies = db.scalars(policy_stmt).all()
    policy_map: Dict[Tuple[int, int], FacilityMedicinePolicy] = {
        (p.facility_id, p.medicine_id): p for p in policies
    }

    batch_stmt = select(InventoryBatch).where(
        InventoryBatch.status == BatchStatus.ACTIVE.value,
        InventoryBatch.expiry_date >= today,
        InventoryBatch.available_quantity > 0,
    )
    if facility_id is not None:
        batch_stmt = batch_stmt.where(InventoryBatch.facility_id == facility_id)
    if medicine_id is not None:
        batch_stmt = batch_stmt.where(InventoryBatch.medicine_id == medicine_id)
    batches = db.scalars(batch_stmt).all()

    usable_map: Dict[Tuple[int, int], int] = {}
    for b in batches:
        key = (b.facility_id, b.medicine_id)
        usable_map[key] = usable_map.get(key, 0) + b.available_quantity

    # Pending purchase orders
    po_stmt = select(PurchaseOrder).where(
        PurchaseOrder.status.in_([PurchaseOrderStatus.PENDING.value, PurchaseOrderStatus.IN_TRANSIT.value])
    )
    if facility_id is not None:
        po_stmt = po_stmt.where(PurchaseOrder.facility_id == facility_id)
    if medicine_id is not None:
        po_stmt = po_stmt.where(PurchaseOrder.medicine_id == medicine_id)
    pos = db.scalars(po_stmt).all()

    po_qty_map: Dict[Tuple[int, int], int] = {}
    po_earliest_date: Dict[Tuple[int, int], date] = {}
    for po in pos:
        key = (po.facility_id, po.medicine_id)
        po_qty_map[key] = po_qty_map.get(key, 0) + po.quantity_ordered
        if key not in po_earliest_date or po.expected_delivery_date < po_earliest_date[key]:
            po_earliest_date[key] = po.expected_delivery_date

    # Confirmed incoming transfers (APPROVED or IN_TRANSIT) — never double-counted with physical stock
    tr_stmt = select(TransferProposal).where(
        TransferProposal.status.in_([TransferStatus.APPROVED.value, TransferStatus.IN_TRANSIT.value])
    )
    if facility_id is not None:
        tr_stmt = tr_stmt.where(TransferProposal.destination_facility_id == facility_id)
    if medicine_id is not None:
        tr_stmt = tr_stmt.where(TransferProposal.medicine_id == medicine_id)
    transfers = db.scalars(tr_stmt).all()

    incoming_tr_map: Dict[Tuple[int, int], int] = {}
    tr_earliest_date: Dict[Tuple[int, int], date] = {}
    for tr in transfers:
        key = (tr.destination_facility_id, tr.medicine_id)
        incoming_tr_map[key] = incoming_tr_map.get(key, 0) + tr.recommended_quantity
        if key not in tr_earliest_date or tr.estimated_delivery_date < tr_earliest_date[key]:
            tr_earliest_date[key] = tr.estimated_delivery_date

    all_keys = set(policy_map.keys()) | set(usable_map.keys())
    series_map = preload_daily_series_map(
        db, facility_id=facility_id, medicine_id=medicine_id, ref_date=today
    )
    alerts: List[StockoutAlertRead] = []

    for fac_id, med_id in all_keys:
        fac = facilities.get(fac_id)
        med = medicines.get(med_id)
        if not fac or not med:
            continue

        policy = policy_map.get((fac_id, med_id))
        safety_stock = policy.safety_stock if policy else 15
        lead_time_days = policy.lead_time_days if policy else 6

        usable_stock = usable_map.get((fac_id, med_id), 0)
        pending_po = po_qty_map.get((fac_id, med_id), 0)
        incoming_tr = incoming_tr_map.get((fac_id, med_id), 0)

        pair_series = series_map.get((fac_id, med_id))
        if pair_series is not None and len(pair_series) > 0:
            adc = float(pair_series.sum() / len(pair_series))
        else:
            adc = 0.0

        forecast = compute_forecast(
            db,
            fac_id,
            med_id,
            horizon_days=14,
            ref_date=today,
            preloaded_series=pair_series if pair_series is not None else pd.Series(dtype=float),
            facility_name_override=fac.name,
            medicine_meta_override=(med.name, med.strength, med.dosage_form),
        )
        forecast_daily = forecast.average_daily_forecast if forecast.average_daily_forecast > 0 else adc

        if forecast_daily > 0:
            days_of_stock: Optional[float] = round(usable_stock / forecast_daily, 2)
            stockout_date: Optional[date] = today + timedelta(days=int(math.floor(usable_stock / forecast_daily)))
        else:
            days_of_stock = None
            stockout_date = None

        reorder_point = round((forecast_daily * lead_time_days) + safety_stock, 2)

        # Check if replenishment (existing PO, confirmed transfer, or a new PO) arrives before stockout
        can_arrive_in_time = False
        if days_of_stock is None:
            can_arrive_in_time = True
        else:
            if days_of_stock >= lead_time_days:
                can_arrive_in_time = True
            elif (fac_id, med_id) in po_earliest_date and stockout_date is not None:
                if po_earliest_date[(fac_id, med_id)] <= stockout_date:
                    can_arrive_in_time = True
            elif (fac_id, med_id) in tr_earliest_date and stockout_date is not None:
                if tr_earliest_date[(fac_id, med_id)] <= stockout_date:
                    can_arrive_in_time = True

        risk_level = _classify_risk(
            usable_stock=usable_stock,
            days_of_stock=days_of_stock,
            reorder_point=reorder_point,
            safety_stock=safety_stock,
            lead_time_days=lead_time_days,
            can_arrive_in_time=can_arrive_in_time,
            forecast_daily=forecast_daily,
        )

        if not include_low and risk_level == "Low":
            continue

        effective_supply = usable_stock + pending_po + incoming_tr
        reorder_required = effective_supply <= reorder_point or usable_stock < safety_stock

        if days_of_stock is None:
            explanation = (
                f"{fac.name} holds {usable_stock} usable units of {med.name} {med.strength} with "
                f"0.0 recorded daily consumption (safety stock threshold: {safety_stock} units)."
            )
        else:
            timing_note = (
                f"Supplier replenishment requires {lead_time_days} days, which exceeds current coverage."
                if days_of_stock < lead_time_days and not can_arrive_in_time
                else f"Coverage against {lead_time_days}-day supplier lead time is {days_of_stock:.2f} days."
            )
            explanation = (
                f"{fac.name} is classified as {risk_level} risk for {med.name} {med.strength}: "
                f"usable stock is {usable_stock} units against forecast demand of {forecast_daily:.2f} units/day "
                f"({days_of_stock:.2f} days of stock; ROP = {reorder_point:.1f} units, safety stock = {safety_stock}). "
                f"{timing_note}"
            )
            if incoming_tr > 0 or pending_po > 0:
                explanation += f" Confirmed incoming supply: {incoming_tr} transfer units, {pending_po} PO units."

        alerts.append(
            StockoutAlertRead(
                id=f"stockout-{fac_id}-{med_id}",
                facility_id=fac_id,
                facility_name=fac.name,
                medicine_id=med_id,
                medicine_name=med.name,
                strength=med.strength,
                dosage_form=med.dosage_form,
                usable_stock=usable_stock,
                pending_po_quantity=pending_po,
                confirmed_incoming_transfer=incoming_tr,
                average_daily_consumption=round(adc, 2),
                forecast_daily_consumption=round(forecast_daily, 2),
                days_of_stock=days_of_stock,
                reorder_point=reorder_point,
                safety_stock=safety_stock,
                supplier_lead_time_days=lead_time_days,
                estimated_stockout_date=stockout_date,
                can_procurement_arrive_in_time=can_arrive_in_time,
                reorder_required=reorder_required,
                risk_level=risk_level,
                explanation=explanation,
            )
        )

    alerts.sort(
        key=lambda a: (
            _RISK_ORDER.get(a.risk_level, 9),
            a.days_of_stock if a.days_of_stock is not None else 9999.0,
        )
    )
    return alerts
