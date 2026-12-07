from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.domain import User
from app.schemas.schemas import ProcurementRecommendationRead
from app.services.procurement import get_procurement_recommendations

router = APIRouter(prefix="/api/procurement", tags=["Procurement Planning"])


@router.get("/recommendations", response_model=List[ProcurementRecommendationRead])
def list_procurement_recommendations(
    facility_id: Optional[int] = Query(default=None),
    medicine_id: Optional[int] = Query(default=None),
    planning_horizon_days: Optional[int] = Query(default=None, ge=1, le=90),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> List[ProcurementRecommendationRead]:
    """Compute net procurement recommendations avoiding duplicate counting of transfers & POs."""
    return get_procurement_recommendations(
        db=db,
        facility_id=facility_id,
        medicine_id=medicine_id,
        planning_horizon_days=planning_horizon_days,
    )
