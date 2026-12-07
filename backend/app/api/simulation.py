from typing import Any, Dict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.domain import User
from app.schemas.schemas import SimulationResultResponse
from app.services.simulation import (
    reset_medicine_shortage_simulation,
    run_medicine_shortage_simulation,
)

router = APIRouter(prefix="/api/simulation", tags=["Simulation"])


@router.post("/medicine-shortage", response_model=SimulationResultResponse)
def trigger_medicine_shortage_simulation(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SimulationResultResponse:
    """Execute the interactive 3-facility Medicine X shortage and redistribution scenario."""
    return run_medicine_shortage_simulation(db=db, user=current_user)


@router.post("/reset")
def reset_simulation(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Reset Medicine X simulation entities from the database."""
    return reset_medicine_shortage_simulation(db=db, user=current_user)
