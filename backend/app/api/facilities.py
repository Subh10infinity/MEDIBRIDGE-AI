from datetime import date
from typing import Dict, List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.domain import BatchStatus, Facility, InventoryBatch, Medicine, User
from app.schemas.schemas import FacilitySummaryRead, MedicineRead
from app.services.expiry import get_expiry_risks
from app.services.stockout import get_stockout_alerts

router = APIRouter(prefix="/api/facilities", tags=["Facilities"])


@router.get("", response_model=List[FacilitySummaryRead])
def list_facilities(
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> List[FacilitySummaryRead]:
    """List all connected healthcare facilities with inventory & risk summaries."""
    today = date.today()
    facilities = db.scalars(select(Facility).order_by(Facility.id.asc())).all()
    batches = db.scalars(
        select(InventoryBatch).where(
            InventoryBatch.status == BatchStatus.ACTIVE.value,
            InventoryBatch.expiry_date >= today,
            InventoryBatch.available_quantity > 0,
        )
    ).all()

    units_by_fac: Dict[int, int] = {}
    meds_by_fac: Dict[int, set] = {}
    for b in batches:
        units_by_fac[b.facility_id] = units_by_fac.get(b.facility_id, 0) + b.available_quantity
        meds_by_fac.setdefault(b.facility_id, set()).add(b.medicine_id)

    alerts = get_stockout_alerts(db, include_low=False, ref_date=today)
    crit_by_fac: Dict[int, int] = {}
    for a in alerts:
        if a.risk_level in {"Critical", "High"}:
            crit_by_fac[a.facility_id] = crit_by_fac.get(a.facility_id, 0) + 1

    expiry_risks = get_expiry_risks(db, only_at_risk=True, ref_date=today)
    exp_by_fac: Dict[int, int] = {}
    for e in expiry_risks:
        if e.estimated_units_at_risk > 0:
            exp_by_fac[e.facility_id] = exp_by_fac.get(e.facility_id, 0) + 1

    return [
        FacilitySummaryRead(
            id=f.id,
            code=f.code,
            name=f.name,
            facility_type=f.facility_type,
            address=f.address,
            city=f.city,
            latitude=f.latitude,
            longitude=f.longitude,
            contact_name=f.contact_name,
            contact_phone=f.contact_phone,
            contact_email=f.contact_email,
            cold_chain_capable=f.cold_chain_capable,
            is_simulation_entity=f.is_simulation_entity,
            total_units=units_by_fac.get(f.id, 0),
            distinct_medicines=len(meds_by_fac.get(f.id, set())),
            expiring_batches_count=exp_by_fac.get(f.id, 0),
            critical_alerts_count=crit_by_fac.get(f.id, 0),
        )
        for f in facilities
    ]


@router.get("/medicines", response_model=List[MedicineRead])
def list_medicines(
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> List[MedicineRead]:
    """List all distinct medicine SKUs (separated by strength and dosage form)."""
    meds = db.scalars(select(Medicine).order_by(Medicine.name.asc(), Medicine.strength.asc())).all()
    return [MedicineRead.model_validate(m) for m in meds]


@router.get("/{facility_id}", response_model=FacilitySummaryRead)
def get_facility(
    facility_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> FacilitySummaryRead:
    """Retrieve details and inventory metrics for a single facility."""
    fac = db.get(Facility, facility_id)
    if not fac:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Facility not found.")

    today = date.today()
    batches = db.scalars(
        select(InventoryBatch).where(
            InventoryBatch.facility_id == facility_id,
            InventoryBatch.status == BatchStatus.ACTIVE.value,
            InventoryBatch.expiry_date >= today,
            InventoryBatch.available_quantity > 0,
        )
    ).all()
    alerts = get_stockout_alerts(db, facility_id=facility_id, include_low=False, ref_date=today)
    exp_risks = get_expiry_risks(db, facility_id=facility_id, only_at_risk=True, ref_date=today)

    return FacilitySummaryRead(
        id=fac.id,
        code=fac.code,
        name=fac.name,
        facility_type=fac.facility_type,
        address=fac.address,
        city=fac.city,
        latitude=fac.latitude,
        longitude=fac.longitude,
        contact_name=fac.contact_name,
        contact_phone=fac.contact_phone,
        contact_email=fac.contact_email,
        cold_chain_capable=fac.cold_chain_capable,
        is_simulation_entity=fac.is_simulation_entity,
        total_units=sum(b.available_quantity for b in batches),
        distinct_medicines=len({b.medicine_id for b in batches}),
        expiring_batches_count=sum(1 for e in exp_risks if e.estimated_units_at_risk > 0),
        critical_alerts_count=sum(1 for a in alerts if a.risk_level in {"Critical", "High"}),
    )
