from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import Select, and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.core.cache import intelligence_cache
from app.models.domain import (
    AuditLog,
    BatchStatus,
    ConsumptionRecord,
    Facility,
    FacilityMedicinePolicy,
    InventoryBatch,
    Medicine,
    User,
)
from app.schemas.schemas import (
    ConsumeInventoryRequest,
    ConsumptionHistoryItem,
    InventoryBatchRead,
    InventoryCreateRequest,
    InventoryItemSummary,
    InventoryUpdateRequest,
)


def record_audit_log(
    db: Session,
    user: Optional[User],
    action: str,
    resource_type: str,
    resource_id: Optional[str],
    details: str,
    facility_id: Optional[int] = None,
) -> None:
    """Persist an audit log entry for security and operational traceability."""
    log = AuditLog(
        user_id=user.id if user else None,
        username=user.username if user else "system",
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        facility_id=facility_id,
        details=details,
    )
    db.add(log)


def refresh_expired_batches(db: Session, ref_date: Optional[date] = None) -> int:
    """Mark any active batches past their expiry date as EXPIRED."""
    today = ref_date or date.today()
    expired = db.scalars(
        select(InventoryBatch).where(
            InventoryBatch.status == BatchStatus.ACTIVE.value,
            InventoryBatch.expiry_date < today,
            InventoryBatch.available_quantity > 0,
        )
    ).all()
    for batch in expired:
        batch.status = BatchStatus.EXPIRED.value
    if expired:
        db.flush()
    return len(expired)


def list_inventory_summary(
    db: Session,
    facility_id: Optional[int] = None,
    medicine_id: Optional[int] = None,
    search: Optional[str] = None,
    expiring_within_days: Optional[int] = None,
    sort_by: str = "medicine_name",
    sort_order: str = "asc",
    limit: int = 100,
    offset: int = 0,
    ref_date: Optional[date] = None,
) -> Tuple[List[InventoryItemSummary], int]:
    """Return facility-medicine inventory aggregates without N+1 queries."""
    today = ref_date or date.today()

    usable_expr = case(
        (
            and_(
                InventoryBatch.status == BatchStatus.ACTIVE.value,
                InventoryBatch.expiry_date >= today,
            ),
            InventoryBatch.available_quantity,
        ),
        else_=0,
    )
    expired_expr = case(
        (
            or_(
                InventoryBatch.status == BatchStatus.EXPIRED.value,
                InventoryBatch.expiry_date < today,
            ),
            InventoryBatch.available_quantity,
        ),
        else_=0,
    )
    nearest_active_expiry = func.min(
        case(
            (
                and_(
                    InventoryBatch.status == BatchStatus.ACTIVE.value,
                    InventoryBatch.available_quantity > 0,
                ),
                InventoryBatch.expiry_date,
            ),
            else_=None,
        )
    )

    stmt: Select = (
        select(
            InventoryBatch.facility_id,
            Facility.name.label("facility_name"),
            Facility.code.label("facility_code"),
            InventoryBatch.medicine_id,
            Medicine.name.label("medicine_name"),
            Medicine.generic_name,
            Medicine.strength,
            Medicine.dosage_form,
            Medicine.unit_of_measurement,
            Medicine.category,
            Medicine.storage_requirement,
            func.sum(InventoryBatch.available_quantity).label("total_available_quantity"),
            func.sum(usable_expr).label("usable_quantity"),
            func.sum(expired_expr).label("expired_quantity"),
            func.count(InventoryBatch.id).label("batch_count"),
            nearest_active_expiry.label("nearest_expiry_date"),
        )
        .join(Facility, Facility.id == InventoryBatch.facility_id)
        .join(Medicine, Medicine.id == InventoryBatch.medicine_id)
        .group_by(
            InventoryBatch.facility_id,
            Facility.name,
            Facility.code,
            InventoryBatch.medicine_id,
            Medicine.name,
            Medicine.generic_name,
            Medicine.strength,
            Medicine.dosage_form,
            Medicine.unit_of_measurement,
            Medicine.category,
            Medicine.storage_requirement,
        )
    )

    if facility_id is not None:
        stmt = stmt.where(InventoryBatch.facility_id == facility_id)
    if medicine_id is not None:
        stmt = stmt.where(InventoryBatch.medicine_id == medicine_id)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Medicine.name.ilike(pattern),
                Medicine.generic_name.ilike(pattern),
                Medicine.category.ilike(pattern),
                Facility.name.ilike(pattern),
            )
        )
    if expiring_within_days is not None:
        cutoff = today + timedelta(days=expiring_within_days)
        stmt = stmt.having(nearest_active_expiry <= cutoff)

    rows = db.execute(stmt).all()

    # Load policies in bulk
    policies = db.scalars(select(FacilityMedicinePolicy)).all()
    policy_map: Dict[Tuple[int, int], FacilityMedicinePolicy] = {
        (p.facility_id, p.medicine_id): p for p in policies
    }

    items: List[InventoryItemSummary] = []
    for row in rows:
        policy = policy_map.get((row.facility_id, row.medicine_id))
        items.append(
            InventoryItemSummary(
                id=f"{row.facility_id}-{row.medicine_id}",
                facility_id=row.facility_id,
                facility_name=row.facility_name,
                facility_code=row.facility_code,
                medicine_id=row.medicine_id,
                medicine_name=row.medicine_name,
                generic_name=row.generic_name,
                strength=row.strength,
                dosage_form=row.dosage_form,
                unit_of_measurement=row.unit_of_measurement,
                category=row.category,
                storage_requirement=row.storage_requirement,
                total_available_quantity=int(row.total_available_quantity or 0),
                usable_quantity=int(row.usable_quantity or 0),
                expired_quantity=int(row.expired_quantity or 0),
                batch_count=int(row.batch_count or 0),
                nearest_expiry_date=row.nearest_expiry_date,
                safety_stock=policy.safety_stock if policy else 15,
                lead_time_days=policy.lead_time_days if policy else 6,
            )
        )

    reverse = sort_order.lower() == "desc"
    sort_key_map = {
        "medicine_name": lambda x: (x.medicine_name.lower(), x.strength.lower()),
        "facility_name": lambda x: x.facility_name.lower(),
        "usable_quantity": lambda x: x.usable_quantity,
        "nearest_expiry_date": lambda x: x.nearest_expiry_date or date.max,
    }
    key_fn = sort_key_map.get(sort_by, sort_key_map["medicine_name"])
    items.sort(key=key_fn, reverse=reverse)

    total = len(items)
    return items[offset : offset + limit], total


def get_batches_for_item(
    db: Session,
    facility_id: int,
    medicine_id: int,
    ref_date: Optional[date] = None,
) -> List[InventoryBatchRead]:
    """Fetch batches for a facility-medicine pair ordered by FEFO (First Expiry, First Out)."""
    today = ref_date or date.today()
    batches = db.scalars(
        select(InventoryBatch)
        .where(
            InventoryBatch.facility_id == facility_id,
            InventoryBatch.medicine_id == medicine_id,
        )
        .order_by(InventoryBatch.expiry_date.asc(), InventoryBatch.id.asc())
    ).all()

    result: List[InventoryBatchRead] = []
    for b in batches:
        days_left = (b.expiry_date - today).days
        result.append(
            InventoryBatchRead(
                id=b.id,
                facility_id=b.facility_id,
                medicine_id=b.medicine_id,
                batch_number=b.batch_number,
                available_quantity=b.available_quantity,
                initial_quantity=b.initial_quantity,
                manufacturing_date=b.manufacturing_date,
                expiry_date=b.expiry_date,
                storage_requirement=b.storage_requirement,
                status=b.status,
                days_until_expiry=days_left,
            )
        )
    return result


def add_inventory_batch(
    db: Session,
    payload: InventoryCreateRequest,
    user: User,
    ref_date: Optional[date] = None,
) -> InventoryBatch:
    """Add a new batch to facility inventory with validation and audit logging."""
    today = ref_date or date.today()
    facility = db.get(Facility, payload.facility_id)
    if not facility:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Facility not found")

    medicine = db.get(Medicine, payload.medicine_id)
    if not medicine:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medicine not found")

    storage_req = payload.storage_requirement or medicine.storage_requirement
    if "refrigerated" in storage_req.lower() and not facility.cold_chain_capable:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Facility '{facility.name}' lacks cold-chain capability for '{medicine.name}'.",
        )

    existing = db.scalar(
        select(InventoryBatch).where(
            InventoryBatch.facility_id == payload.facility_id,
            InventoryBatch.medicine_id == payload.medicine_id,
            InventoryBatch.batch_number == payload.batch_number,
        )
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Batch '{payload.batch_number}' already exists for this facility and medicine.",
        )

    batch_status = BatchStatus.EXPIRED.value if payload.expiry_date < today else BatchStatus.ACTIVE.value
    batch = InventoryBatch(
        facility_id=payload.facility_id,
        medicine_id=payload.medicine_id,
        batch_number=payload.batch_number.strip(),
        available_quantity=payload.quantity,
        initial_quantity=payload.quantity,
        manufacturing_date=payload.manufacturing_date,
        expiry_date=payload.expiry_date,
        storage_requirement=storage_req,
        status=batch_status,
    )
    db.add(batch)
    db.flush()

    # Ensure policy exists
    policy = db.scalar(
        select(FacilityMedicinePolicy).where(
            FacilityMedicinePolicy.facility_id == payload.facility_id,
            FacilityMedicinePolicy.medicine_id == payload.medicine_id,
        )
    )
    if not policy:
        db.add(
            FacilityMedicinePolicy(
                facility_id=payload.facility_id,
                medicine_id=payload.medicine_id,
                safety_stock=15,
                lead_time_days=6,
                min_order_quantity=20,
                target_coverage_days=21,
            )
        )

    record_audit_log(
        db=db,
        user=user,
        action="INVENTORY_BATCH_CREATED",
        resource_type="inventory_batch",
        resource_id=str(batch.id),
        facility_id=payload.facility_id,
        details=f"Added batch {batch.batch_number} ({payload.quantity} units) of {medicine.name} {medicine.strength}.",
    )
    db.commit()
    db.refresh(batch)
    intelligence_cache.clear()
    return batch


def update_inventory_batch(
    db: Session,
    batch_id: int,
    payload: InventoryUpdateRequest,
    user: User,
    ref_date: Optional[date] = None,
) -> InventoryBatch:
    """Update an existing inventory batch."""
    today = ref_date or date.today()
    batch = db.get(InventoryBatch, batch_id)
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inventory batch not found")

    if payload.available_quantity is not None:
        batch.available_quantity = payload.available_quantity
        if batch.available_quantity == 0 and payload.status is None:
            batch.status = BatchStatus.DEPLETED.value
        elif batch.available_quantity > 0 and batch.status == BatchStatus.DEPLETED.value:
            batch.status = (
                BatchStatus.EXPIRED.value if batch.expiry_date < today else BatchStatus.ACTIVE.value
            )

    if payload.expiry_date is not None:
        if payload.expiry_date <= batch.manufacturing_date:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Expiry date must be after manufacturing date.",
            )
        batch.expiry_date = payload.expiry_date

    if payload.status is not None:
        batch.status = payload.status
    elif batch.expiry_date < today and batch.available_quantity > 0:
        batch.status = BatchStatus.EXPIRED.value

    record_audit_log(
        db=db,
        user=user,
        action="INVENTORY_BATCH_UPDATED",
        resource_type="inventory_batch",
        resource_id=str(batch.id),
        facility_id=batch.facility_id,
        details=f"Updated batch {batch.batch_number}: qty={batch.available_quantity}, status={batch.status}. {payload.notes or ''}".strip(),
    )
    db.commit()
    db.refresh(batch)
    intelligence_cache.clear()
    return batch


def consume_inventory_fefo(
    db: Session,
    payload: ConsumeInventoryRequest,
    user: User,
    ref_date: Optional[date] = None,
) -> List[Dict]:
    """Consume medicine from active non-expired batches following FEFO order."""
    today = ref_date or date.today()
    consume_date = payload.consumption_date or today

    batches = db.scalars(
        select(InventoryBatch)
        .where(
            InventoryBatch.facility_id == payload.facility_id,
            InventoryBatch.medicine_id == payload.medicine_id,
            InventoryBatch.status == BatchStatus.ACTIVE.value,
            InventoryBatch.expiry_date >= today,
            InventoryBatch.available_quantity > 0,
        )
        .order_by(InventoryBatch.expiry_date.asc(), InventoryBatch.id.asc())
    ).all()

    total_usable = sum(b.available_quantity for b in batches)
    if total_usable < payload.quantity:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Insufficient usable stock: requested {payload.quantity}, available {total_usable}.",
        )

    remaining = payload.quantity
    allocations: List[Dict] = []

    for batch in batches:
        if remaining <= 0:
            break
        take = min(batch.available_quantity, remaining)
        batch.available_quantity -= take
        if batch.available_quantity == 0:
            batch.status = BatchStatus.DEPLETED.value

        db.add(
            ConsumptionRecord(
                facility_id=payload.facility_id,
                medicine_id=payload.medicine_id,
                batch_id=batch.id,
                quantity_consumed=take,
                consumption_date=consume_date,
                recorded_by_user_id=user.id,
                notes=payload.notes or "FEFO clinical dispensing",
            )
        )
        allocations.append(
            {
                "batch_id": batch.id,
                "batch_number": batch.batch_number,
                "quantity_consumed": take,
                "expiry_date": batch.expiry_date.isoformat(),
                "remaining_in_batch": batch.available_quantity,
            }
        )
        remaining -= take

    record_audit_log(
        db=db,
        user=user,
        action="INVENTORY_CONSUMED_FEFO",
        resource_type="inventory",
        resource_id=f"{payload.facility_id}-{payload.medicine_id}",
        facility_id=payload.facility_id,
        details=f"Consumed {payload.quantity} units via FEFO across {len(allocations)} batch(es).",
    )
    db.commit()
    intelligence_cache.clear()
    return allocations


def list_consumption_history(
    db: Session,
    facility_id: Optional[int] = None,
    medicine_id: Optional[int] = None,
    limit: int = 100,
) -> List[ConsumptionHistoryItem]:
    """Return recent consumption records with facility and medicine metadata."""
    stmt = (
        select(
            ConsumptionRecord.id,
            ConsumptionRecord.facility_id,
            Facility.name.label("facility_name"),
            ConsumptionRecord.medicine_id,
            Medicine.name.label("medicine_name"),
            Medicine.strength,
            Medicine.dosage_form,
            ConsumptionRecord.batch_id,
            ConsumptionRecord.quantity_consumed,
            ConsumptionRecord.consumption_date,
            ConsumptionRecord.notes,
        )
        .join(Facility, Facility.id == ConsumptionRecord.facility_id)
        .join(Medicine, Medicine.id == ConsumptionRecord.medicine_id)
        .order_by(ConsumptionRecord.consumption_date.desc(), ConsumptionRecord.id.desc())
        .limit(limit)
    )
    if facility_id is not None:
        stmt = stmt.where(ConsumptionRecord.facility_id == facility_id)
    if medicine_id is not None:
        stmt = stmt.where(ConsumptionRecord.medicine_id == medicine_id)

    rows = db.execute(stmt).all()
    return [
        ConsumptionHistoryItem(
            id=r.id,
            facility_id=r.facility_id,
            facility_name=r.facility_name,
            medicine_id=r.medicine_id,
            medicine_name=r.medicine_name,
            strength=r.strength,
            dosage_form=r.dosage_form,
            batch_id=r.batch_id,
            quantity_consumed=r.quantity_consumed,
            consumption_date=r.consumption_date,
            notes=r.notes,
        )
        for r in rows
    ]
