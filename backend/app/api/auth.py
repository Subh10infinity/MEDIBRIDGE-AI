from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user
from app.core.security import create_access_token, hash_password, verify_password
from app.database.session import get_db
from app.models.domain import User, UserRole
from app.schemas.schemas import LoginRequest, RegisterRequest, TokenResponse, UserRead
from app.services.inventory_service import record_audit_log

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Authenticate a user by username or email and issue a signed JWT access token."""
    ident = payload.username.strip()
    user = db.scalar(
        select(User).where(or_(User.username == ident, User.email == ident.lower()))
    )
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated.",
        )

    token = create_access_token(
        subject=user.username,
        role=user.role,
        facility_id=user.facility_id,
    )
    record_audit_log(
        db=db,
        user=user,
        action="USER_LOGIN",
        resource_type="user",
        resource_id=str(user.id),
        facility_id=user.facility_id,
        details=f"Authenticated session started for role {user.role}.",
    )
    db.commit()
    return TokenResponse(access_token=token, user=UserRead.model_validate(user))


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> UserRead:
    """
    Register a new user. Elevated roles (ADMIN, FACILITY_MANAGER) require an
    authenticated ADMIN caller; unauthenticated self-registration is limited to PHARMACIST.
    """
    if payload.role != UserRole.PHARMACIST.value:
        if not current_user or current_user.role != UserRole.ADMIN.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only ADMIN users can assign ADMIN or FACILITY_MANAGER roles.",
            )

    existing_u = db.scalar(select(User).where(User.username == payload.username.strip()))
    if existing_u:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists.")

    existing_e = db.scalar(select(User).where(User.email == payload.email.strip().lower()))
    if existing_e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered.")

    user = User(
        username=payload.username.strip(),
        email=payload.email.strip().lower(),
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=payload.role,
        facility_id=payload.facility_id,
        is_active=True,
    )
    db.add(user)
    db.flush()
    record_audit_log(
        db=db,
        user=current_user or user,
        action="USER_REGISTERED",
        resource_type="user",
        resource_id=str(user.id),
        facility_id=user.facility_id,
        details=f"Registered user {user.username} with role {user.role}.",
    )
    db.commit()
    db.refresh(user)
    return UserRead.model_validate(user)


@router.get("/me", response_model=UserRead)
def get_me(current_user: User = Depends(get_current_user)) -> UserRead:
    """Return the authenticated user's profile."""
    return UserRead.model_validate(current_user)
