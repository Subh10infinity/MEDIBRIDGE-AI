from typing import List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.database.session import get_db
from app.models.domain import TransferProposal, User, UserRole
from app.schemas.schemas import TransferProposalRead
from app.services.redistribution import (
    approve_transfer_proposal,
    complete_transfer_proposal,
    generate_redistribution_proposals,
    list_transfer_proposals,
    reject_transfer_proposal,
)

router = APIRouter(prefix="/api/redistribution", tags=["Redistribution"])


def _ensure_transfer_approval_scope(user: User, proposal: TransferProposal) -> None:
    """Admins can approve/reject any transfer; Facility Managers only for their assigned facility."""
    if user.role == UserRole.ADMIN.value:
        return
    if user.role == UserRole.FACILITY_MANAGER.value:
        if user.facility_id in (proposal.source_facility_id, proposal.destination_facility_id):
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Facility managers can only approve or reject transfers involving their assigned facility.",
        )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Only ADMIN or authorised FACILITY_MANAGER users can approve or reject transfers.",
    )


@router.post("/generate", response_model=List[TransferProposalRead])
def generate_proposals(
    medicine_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.FACILITY_MANAGER)),
) -> List[TransferProposalRead]:
    """Run constrained redistribution optimization and generate validated transfer proposals."""
    return generate_redistribution_proposals(db=db, user=current_user, medicine_id=medicine_id)


@router.get("/proposals", response_model=List[TransferProposalRead])
def get_proposals(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    facility_id: Optional[int] = Query(default=None),
    medicine_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> List[TransferProposalRead]:
    """List redistribution transfer proposals."""
    return list_transfer_proposals(
        db=db,
        status_filter=status_filter,
        facility_id=facility_id,
        medicine_id=medicine_id,
    )


@router.post("/{proposal_id}/approve", response_model=TransferProposalRead)
def approve_proposal(
    proposal_id: int,
    complete_immediately: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.FACILITY_MANAGER)),
) -> TransferProposalRead:
    """Authorised human approval of a transfer proposal."""
    proposal = db.get(TransferProposal, proposal_id)
    if not proposal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transfer proposal not found.")
    _ensure_transfer_approval_scope(current_user, proposal)
    return approve_transfer_proposal(
        db=db,
        proposal_id=proposal_id,
        user=current_user,
        complete_immediately=complete_immediately,
    )


@router.post("/{proposal_id}/complete", response_model=TransferProposalRead)
def complete_proposal(
    proposal_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.FACILITY_MANAGER)),
) -> TransferProposalRead:
    """Complete an approved transfer and atomically update physical batch inventories."""
    proposal = db.get(TransferProposal, proposal_id)
    if not proposal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transfer proposal not found.")
    _ensure_transfer_approval_scope(current_user, proposal)
    return complete_transfer_proposal(db=db, proposal_id=proposal_id, user=current_user)


@router.post("/{proposal_id}/reject", response_model=TransferProposalRead)
def reject_proposal(
    proposal_id: int,
    reason: Optional[str] = Body(default=None, embed=True),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.FACILITY_MANAGER)),
) -> TransferProposalRead:
    """Reject a transfer proposal with optional reason."""
    proposal = db.get(TransferProposal, proposal_id)
    if not proposal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transfer proposal not found.")
    _ensure_transfer_approval_scope(current_user, proposal)
    return reject_transfer_proposal(db=db, proposal_id=proposal_id, user=current_user, reason=reason)
