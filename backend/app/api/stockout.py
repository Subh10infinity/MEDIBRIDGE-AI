from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.domain import User
from app.schemas.schemas import StockoutAlertRead
from app.services.stockout import evaluate_stockout_for_pair, get_stockout_alerts

router = APIRouter(prefix="/api/stockout", tags=["Stockout Intelligence"])


@router.get("/alerts", response_model=List[StockoutAlertRead])
def list_stockout_alerts(
    facility_id: Optional[int] = Query(default=None),
    medicine_id: Optional[int] = Query(default=None),
    include_low: bool = Query(default=False),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> List[StockoutAlertRead]:
    """List predictive stockout alerts ranked by severity and days of stock."""
    return get_stockout_alerts(
        db=db,
        facility_id=facility_id,
        medicine_id=medicine_id,
        include_low=include_low,
    )


@router.get("/{facility_id}/{medicine_id}", response_model=StockoutAlertRead)
def get_pair_stockout(
    facility_id: int,
    medicine_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> StockoutAlertRead:
    """Get detailed stockout risk evaluation for a specific facility-medicine pair."""
    alert = evaluate_stockout_for_pair(db=db, facility_id=facility_id, medicine_id=medicine_id)
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No tracked inventory or policy found for this facility and medicine.",
        )
    return alert
