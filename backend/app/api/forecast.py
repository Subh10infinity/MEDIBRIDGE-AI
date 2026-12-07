from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.domain import Facility, Medicine, User
from app.schemas.schemas import ForecastResponse
from app.services.forecasting import compute_forecast

router = APIRouter(prefix="/api/forecast", tags=["Forecasting"])


@router.get("/{facility_id}/{medicine_id}", response_model=ForecastResponse)
def get_demand_forecast(
    facility_id: int,
    medicine_id: int,
    horizon_days: int = Query(default=14, ge=1, le=90),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> ForecastResponse:
    """Compute AI demand forecast (7, 14, or 30 days) with chronological validation metrics."""
    if not db.get(Facility, facility_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Facility not found.")
    if not db.get(Medicine, medicine_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medicine not found.")
    return compute_forecast(
        db=db,
        facility_id=facility_id,
        medicine_id=medicine_id,
        horizon_days=horizon_days,
    )
