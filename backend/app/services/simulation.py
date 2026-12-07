from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.cache import intelligence_cache
from app.models.domain import (
    BatchStatus,
    ConsumptionRecord,
    Facility,
    FacilityMedicinePolicy,
    InventoryBatch,
    Medicine,
    Supplier,
    TransferProposal,
    User,
)
from app.schemas.schemas import SimulationResultResponse
from app.services.inventory_service import record_audit_log
from app.services.procurement import get_procurement_recommendations
from app.services.redistribution import generate_redistribution_proposals, list_transfer_proposals
from app.services.stockout import evaluate_stockout_for_pair

_SIM_FAC_CODES = ("SIM-FAC-A", "SIM-FAC-B", "SIM-FAC-C")
_SIM_MED_SKU = "SIM-MED-X-500"


def reset_medicine_shortage_simulation(db: Session, user: Optional[User] = None) -> Dict[str, Any]:
    """Remove all Medicine X simulation records cleanly from the database."""
    sim_med = db.scalar(select(Medicine).where(Medicine.sku == _SIM_MED_SKU))
    sim_facs = db.scalars(select(Facility).where(Facility.code.in_(_SIM_FAC_CODES))).all()
    sim_fac_ids = [f.id for f in sim_facs]

    if sim_med:
        db.execute(delete(TransferProposal).where(TransferProposal.medicine_id == sim_med.id))
        db.execute(delete(ConsumptionRecord).where(ConsumptionRecord.medicine_id == sim_med.id))
        db.execute(delete(InventoryBatch).where(InventoryBatch.medicine_id == sim_med.id))
        db.execute(delete(FacilityMedicinePolicy).where(FacilityMedicinePolicy.medicine_id == sim_med.id))
        db.delete(sim_med)

    if sim_fac_ids:
        db.execute(delete(TransferProposal).where(TransferProposal.source_facility_id.in_(sim_fac_ids)))
        db.execute(delete(TransferProposal).where(TransferProposal.destination_facility_id.in_(sim_fac_ids)))
        db.execute(delete(Facility).where(Facility.id.in_(sim_fac_ids)))

    record_audit_log(
        db=db,
        user=user,
        action="SIMULATION_RESET",
        resource_type="simulation",
        resource_id=_SIM_MED_SKU,
        details="Reset Medicine X 3-facility shortage simulation.",
    )
    db.commit()
    intelligence_cache.clear()
    return {"status": "reset", "message": "Medicine X simulation data cleared."}


def run_medicine_shortage_simulation(
    db: Session,
    user: Optional[User] = None,
    ref_date: Optional[date] = None,
) -> SimulationResultResponse:
    """
    Execute the interactive 3-facility Medicine X shortage simulation:
    - Facility A: stock 5, ADC 3, safety stock 5 (1.67 days coverage)
    - Facility B: stock 100, ADC 2, safety stock 15
    - Facility C: stock 20, ADC 2, safety stock 10
    - Supplier lead time: 6 days
    Runs live forecasting, stockout detection, constrained redistribution, and procurement planning.
    """
    today = ref_date or date.today()

    # Reset any previous run to ensure deterministic, repeatable execution
    reset_medicine_shortage_simulation(db, user=user)

    supplier = db.scalar(select(Supplier).limit(1))
    if not supplier:
        supplier = Supplier(
            name="MedSupply Simulation Logistics",
            contact_email="dispatch@medsupply-sim.local",
            default_lead_time_days=6,
            reliability_score=0.96,
        )
        db.add(supplier)
        db.flush()

    fac_a = Facility(
        code="SIM-FAC-A",
        name="Facility A (Sim Rural Clinic)",
        facility_type="Community Clinic",
        address="100 Last-Mile Way",
        city="North Sector",
        latitude=12.9716,
        longitude=77.5946,
        contact_name="Dr. Asha Verma",
        contact_phone="+91-80-4000-0001",
        contact_email="facility-a@medibridge.local",
        cold_chain_capable=True,
        is_simulation_entity=True,
    )
    fac_b = Facility(
        code="SIM-FAC-B",
        name="Facility B (Sim Regional Hub)",
        facility_type="Tertiary Hospital",
        address="250 Central Corridor",
        city="Metro Hub",
        latitude=13.0827,
        longitude=77.6200,
        contact_name="Dr. Vikram Rao",
        contact_phone="+91-80-4000-0002",
        contact_email="facility-b@medibridge.local",
        cold_chain_capable=True,
        is_simulation_entity=True,
    )
    fac_c = Facility(
        code="SIM-FAC-C",
        name="Facility C (Sim District Hospital)",
        facility_type="District Hospital",
        address="42 East Ridge Road",
        city="East District",
        latitude=12.9141,
        longitude=77.7100,
        contact_name="Dr. Meera Nair",
        contact_phone="+91-80-4000-0003",
        contact_email="facility-c@medibridge.local",
        cold_chain_capable=True,
        is_simulation_entity=True,
    )
    db.add_all([fac_a, fac_b, fac_c])
    db.flush()

    med_x = Medicine(
        sku=_SIM_MED_SKU,
        name="Medicine X",
        generic_name="Essential Simulation Compound X",
        strength="500 mg",
        dosage_form="Tablet",
        unit_of_measurement="tablet",
        category="Essential Critical Care",
        storage_requirement="Room Temperature",
        unit_cost=12.50,
        is_critical_essential=True,
    )
    db.add(med_x)
    db.flush()

    configs = [
        (fac_a, 5, 3, 5, "SIM-BX-A01"),
        (fac_b, 100, 2, 15, "SIM-BX-B01"),
        (fac_c, 20, 2, 10, "SIM-BX-C01"),
    ]

    for fac, stock_qty, daily_adc, safety_qty, batch_no in configs:
        db.add(
            FacilityMedicinePolicy(
                facility_id=fac.id,
                medicine_id=med_x.id,
                supplier_id=supplier.id,
                safety_stock=safety_qty,
                lead_time_days=6,
                min_order_quantity=20,
                target_coverage_days=14,
            )
        )
        db.add(
            InventoryBatch(
                facility_id=fac.id,
                medicine_id=med_x.id,
                batch_number=batch_no,
                available_quantity=stock_qty,
                initial_quantity=stock_qty + daily_adc * 14,
                manufacturing_date=today - timedelta(days=90),
                expiry_date=today + timedelta(days=180),
                storage_requirement="Room Temperature",
                status=BatchStatus.ACTIVE.value,
            )
        )
        # Seed 14 days of exact steady consumption so WMA yields exact ADC (3, 2, 2)
        for d_offset in range(14, 0, -1):
            db.add(
                ConsumptionRecord(
                    facility_id=fac.id,
                    medicine_id=med_x.id,
                    quantity_consumed=daily_adc,
                    consumption_date=today - timedelta(days=d_offset),
                    notes="Medicine X simulation historical consumption",
                )
            )

    db.commit()
    intelligence_cache.clear()

    # Capture BEFORE state using actual Stockout Engine
    before_state: List[Dict[str, Any]] = []
    for fac in (fac_a, fac_b, fac_c):
        alert = evaluate_stockout_for_pair(db, fac.id, med_x.id, ref_date=today)
        if alert:
            before_state.append(
                {
                    "facility_id": fac.id,
                    "facility_name": fac.name,
                    "available_stock": alert.usable_stock,
                    "average_daily_consumption": alert.average_daily_consumption,
                    "safety_stock": alert.safety_stock,
                    "days_of_stock": alert.days_of_stock,
                    "risk_level": alert.risk_level,
                    "can_procurement_arrive_in_time": alert.can_procurement_arrive_in_time,
                }
            )

    # Execute actual Redistribution Engine for Medicine X
    created = generate_redistribution_proposals(db, user=user, medicine_id=med_x.id, ref_date=today)
    proposal = created[0] if created else None
    if not proposal:
        existing = list_transfer_proposals(db, medicine_id=med_x.id, ref_date=today)
        proposal = existing[0] if existing else None

    # Compute projected AFTER-transfer state
    transfer_qty = proposal.recommended_quantity if proposal else 0
    after_transfer_state: List[Dict[str, Any]] = []
    for row in before_state:
        new_stock = row["available_stock"]
        if proposal and row["facility_id"] == proposal.destination_facility_id:
            new_stock += transfer_qty
        elif proposal and row["facility_id"] == proposal.source_facility_id:
            new_stock = max(0, new_stock - transfer_qty)

        adc = row["average_daily_consumption"]
        new_dos = round(new_stock / adc, 2) if adc > 0 else None
        new_risk = (
            "Critical"
            if new_dos is not None and new_dos <= 3.0
            else "High"
            if (new_dos is not None and new_dos <= 7.0) or new_stock < row["safety_stock"]
            else "Medium"
            if new_dos is not None and new_dos <= 14.0
            else "Low"
        )
        after_transfer_state.append(
            {
                "facility_id": row["facility_id"],
                "facility_name": row["facility_name"],
                "projected_stock": new_stock,
                "average_daily_consumption": adc,
                "safety_stock": row["safety_stock"],
                "projected_days_of_stock": new_dos,
                "recalculated_risk_level": new_risk,
            }
        )

    # Run Procurement Planner for Facility A accounting for the proposed transfer
    proc_recs = get_procurement_recommendations(
        db,
        facility_id=fac_a.id,
        medicine_id=med_x.id,
        include_proposed_transfers=True,
        ref_date=today,
    )
    proc_after = proc_recs[0] if proc_recs else None

    explanation = (
        f"Before redistribution, Facility A holds 5 units at 3.0 units/day (1.67 days of stock), "
        f"which is below the 6-day supplier lead time. Facility B holds 100 units (safety stock 15, "
        f"6-day demand 12 -> 73 transferable surplus units), whereas Facility C holds 20 units "
        f"(safety stock 10 + 6-day demand 12 = 22 -> 0 transferable surplus). "
        f"The optimizer recommends transferring {transfer_qty} units from Facility B to Facility A. "
        f"Post-transfer, Facility A reaches {5 + transfer_qty} units (~{round((5 + transfer_qty) / 3.0, 2)} days of coverage), "
        f"Facility B retains {100 - transfer_qty} units, and Facility C remains at 20 units. "
        f"This bridges Facility A's 6-day procurement lead-time horizon, but does not satisfy its "
        f"additional 5-unit safety-buffer requirement (ROP = 23 units), so a follow-up procurement order is still recommended."
    )

    record_audit_log(
        db=db,
        user=user,
        action="SIMULATION_EXECUTED",
        resource_type="simulation",
        resource_id=_SIM_MED_SKU,
        details=f"Executed Medicine X simulation: proposed transfer of {transfer_qty} units.",
    )
    db.commit()

    return SimulationResultResponse(
        scenario_name="Medicine X 3-Facility Last-Mile Shortage Simulation",
        medicine_name=f"{med_x.name} {med_x.strength}",
        supplier_lead_time_days=6,
        before_state=before_state,
        proposed_transfer=proposal,
        after_transfer_state=after_transfer_state,
        procurement_after_transfer=proc_after,
        explanation=explanation,
    )
