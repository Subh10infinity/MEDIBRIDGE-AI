from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import ensure_facility_write_access, get_current_user
from app.database.session import get_db
from app.models.domain import InventoryBatch, User
from app.schemas.schemas import (
    ConsumeInventoryRequest,
    ConsumptionHistoryItem,
    InventoryBatchRead,
    InventoryCreateRequest,
    InventoryItemSummary,
    InventoryUpdateRequest,
)
from app.services.inventory_service import (
    add_inventory_batch,
    consume_inventory_fefo,
    get_batches_for_item,
    list_consumption_history,
    list_inventory_summary,
    update_inventory_batch,
)

router = APIRouter(prefix="/api/inventory", tags=["Inventory"])


@router.get("")
def get_inventory(
    facility_id: Optional[int] = Query(default=None),
    medicine_id: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None),
    expiring_within_days: Optional[int] = Query(default=None, ge=0),
    sort_by: str = Query(default="medicine_name"),
    sort_order: str = Query(default="asc"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """List aggregated facility-medicine inventory with filtering, sorting, and pagination."""
    items, total = list_inventory_summary(
        db=db,
        facility_id=facility_id,
        medicine_id=medicine_id,
        search=search,
        expiring_within_days=expiring_within_days,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
        offset=offset,
    )
    return {
        "items": [i.model_dump() for i in items],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.post("", response_model=InventoryBatchRead, status_code=status.HTTP_201_CREATED)
def create_inventory_batch(
    payload: InventoryCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> InventoryBatchRead:
    """Create a new medicine inventory batch at an authorised facility."""
    ensure_facility_write_access(current_user, payload.facility_id)
    batch = add_inventory_batch(db=db, payload=payload, user=current_user)
    return InventoryBatchRead.model_validate(batch)


@router.post("/consume")
def record_consumption(
    payload: ConsumeInventoryRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Record medicine consumption using strict FEFO batch deduction."""
    ensure_facility_write_access(current_user, payload.facility_id)
    allocations = consume_inventory_fefo(db=db, payload=payload, user=current_user)
    return {
        "facility_id": payload.facility_id,
        "medicine_id": payload.medicine_id,
        "quantity_consumed": payload.quantity,
        "fefo_allocations": allocations,
    }


@router.get("/history", response_model=List[ConsumptionHistoryItem])
def get_inventory_history(
    facility_id: Optional[int] = Query(default=None),
    medicine_id: Optional[int] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> List[ConsumptionHistoryItem]:
    """Retrieve historical consumption records."""
    return list_consumption_history(
        db=db,
        facility_id=facility_id,
        medicine_id=medicine_id,
        limit=limit,
    )


@router.put("/{batch_id}", response_model=InventoryBatchRead)
def update_batch(
    batch_id: int,
    payload: InventoryUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> InventoryBatchRead:
    """Update quantity, status, or expiry date of a specific inventory batch."""
    existing = db.get(InventoryBatch, batch_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inventory batch not found")
    ensure_facility_write_access(current_user, existing.facility_id)
    batch = update_inventory_batch(db=db, batch_id=batch_id, payload=payload, user=current_user)
    return InventoryBatchRead.model_validate(batch)


@router.get("/{item_id}/batches", response_model=List[InventoryBatchRead])
def get_item_batches(
    item_id: str,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> List[InventoryBatchRead]:
    """
    Get FEFO-ordered batches for a facility-medicine composite ID ('{facility_id}-{medicine_id}')
    or for a single batch ID.
    """
    if "-" in item_id:
        parts = item_id.split("-", 1)
        try:
            fac_id = int(parts[0])
            med_id = int(parts[1])
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid inventory ID format.")
        return get_batches_for_item(db=db, facility_id=fac_id, medicine_id=med_id)

    try:
        batch_id = int(item_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid inventory ID.")
    batch = db.get(InventoryBatch, batch_id)
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inventory batch not found.")
    return get_batches_for_item(db=db, facility_id=batch.facility_id, medicine_id=batch.medicine_id)
