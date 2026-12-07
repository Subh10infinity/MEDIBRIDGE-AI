from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.domain import User
from app.schemas.schemas import ExpiryRiskRead
from app.services.expiry import get_expiry_risks

router = APIRouter(prefix="/api/expiry", tags=["Expiry Intelligence"])


@router.get("/risks", response_model=List[ExpiryRiskRead])
def list_expiry_risks(
    facility_id: Optional[int] = Query(default=None),
    medicine_id: Optional[int] = Query(default=None),
    only_at_risk: bool = Query(default=True),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> List[ExpiryRiskRead]:
    """List FEFO-aware batch expiry risk assessments."""
    return get_expiry_risks(
        db=db,
        facility_id=facility_id,
        medicine_id=medicine_id,
        only_at_risk=only_at_risk,
    )
