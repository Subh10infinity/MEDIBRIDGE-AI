from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.domain import User
from app.schemas.schemas import DashboardInsightsResponse, InsightItemRead
from app.services.explanations import get_dashboard_insights, get_insight_by_id

router = APIRouter(prefix="/api/insights", tags=["AI Decision Intelligence"])


@router.get("/dashboard", response_model=DashboardInsightsResponse)
def dashboard_insights(
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> DashboardInsightsResponse:
    """Return live network KPIs, risk distribution, and grounded AI decision insights."""
    return get_dashboard_insights(db=db)


@router.get("/{recommendation_id}", response_model=InsightItemRead)
def recommendation_insight(
    recommendation_id: str,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> InsightItemRead:
    """Return detailed explanation for a specific alert, expiry risk, or procurement item."""
    item = get_insight_by_id(db=db, recommendation_id=recommendation_id)
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recommendation insight not found.",
        )
    return item
