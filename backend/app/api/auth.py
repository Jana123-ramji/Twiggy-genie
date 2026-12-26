from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from backend.app.auth.city_coords import SUPPORTED_CITIES
from backend.app.auth.deps import get_current_user
from backend.app.database import get_db
from backend.app.guardrails.policies import CANONICAL_ALLERGENS, SUPPORTED_DIETS
from backend.app.models import User
from backend.app.schemas.commerce import (
    AuthResponse,
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    UserProfile,
)
from backend.app.services.auth_service import (
    issue_eval_token,
    login_user,
    register_user,
    update_user_profile,
)

router = APIRouter(prefix="/api", tags=["Auth & Profile"])


@router.post("/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> AuthResponse:
    return register_user(db, payload)


@router.post("/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    return login_user(db, payload)


@router.get("/auth/me", response_model=UserProfile)
def me(user: User = Depends(get_current_user)) -> UserProfile:
    return UserProfile.model_validate(user)


@router.patch("/profile", response_model=UserProfile)
def update_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfile:
    return update_user_profile(db, user, payload)


@router.get("/meta/options")
def get_options() -> dict:
    return {
        "cities": SUPPORTED_CITIES,
        "diets": list(SUPPORTED_DIETS),
        "allergens": list(CANONICAL_ALLERGENS),
    }


@router.post("/eval/token", response_model=EvalTokenResponse, status_code=status.HTTP_201_CREATED)
def eval_token(payload: EvalTokenRequest, db: Session = Depends(get_db)) -> EvalTokenResponse:
    """Mandatory M1 endpoint: creates a fresh isolated user per call and returns its bearer token."""
    return issue_eval_token(db, payload)
