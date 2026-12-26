from __future__ import annotations

import secrets
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.auth.city_coords import get_city_coords, normalize_city
from backend.app.auth.security import create_access_token, hash_password, verify_password
from backend.app.guardrails.policies import normalize_allergens, normalize_diet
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


def register_user(db: Session, payload: RegisterRequest) -> AuthResponse:
    email_norm = payload.email.strip().lower()
    existing = db.scalar(select(User).where(User.email == email_norm))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    city_norm = normalize_city(payload.city)
    lat, lng, address = payload.lat, payload.lng, payload.delivery_address
    city_info = get_city_coords(city_norm)
    if (lat is None or lng is None) and city_info is not None:
        lat, lng, default_addr = city_info
        if not address:
            address = default_addr

    user = User(
        name=payload.name.strip(),
        email=email_norm,
        password_hash=hash_password(payload.password),
        city=city_norm,
        delivery_address=address,
        lat=lat,
        lng=lng,
        diet=normalize_diet(payload.diet),
        allergens=normalize_allergens(payload.allergens),
        default_budget=payload.default_budget,
        is_eval_user=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, is_eval_user=False)
    return AuthResponse(token=token, user=UserProfile.model_validate(user))


def login_user(db: Session, payload: LoginRequest) -> AuthResponse:
    email_norm = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email_norm))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    token = create_access_token(user.id, is_eval_user=user.is_eval_user)
    return AuthResponse(token=token, user=UserProfile.model_validate(user))


def issue_eval_token(db: Session, payload: EvalTokenRequest) -> EvalTokenResponse:
    """Mandatory M1 endpoint: create a brand-new isolated user per call and return its bearer token."""
    city_norm = normalize_city(payload.city)
    city_info = get_city_coords(city_norm)
    lat, lng, address = payload.lat, payload.lng, payload.delivery_address
    if (lat is None or lng is None) and city_info is not None:
        lat, lng, default_addr = city_info
        if not address:
            address = default_addr

    unique_tag = secrets.token_hex(8)
    user = User(
        name=f"Eval User {unique_tag[:6]}",
        email=f"eval_{unique_tag}@eval.twiggy.local",
        password_hash=hash_password(secrets.token_urlsafe(24)),
        city=city_norm,
        delivery_address=address,
        lat=lat,
        lng=lng,
        diet=normalize_diet(payload.diet),
        allergens=normalize_allergens(payload.allergens),
        default_budget=payload.budget,
        is_eval_user=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, is_eval_user=True)
    return EvalTokenResponse(
        token=token,
        user_id=user.id,
        diet=user.diet,
        allergens=user.allergens,
        city=user.city,
        budget=user.default_budget,
    )


def update_user_profile(db: Session, user: User, payload: ProfileUpdateRequest) -> UserProfile:
    if payload.name is not None:
        user.name = payload.name.strip()
    if payload.city is not None:
        new_city = normalize_city(payload.city)
        city_changed = new_city.lower() != (user.city or "").lower()
        user.city = new_city
        if city_changed and payload.lat is None and payload.lng is None:
            info = get_city_coords(new_city)
            if info:
                user.lat, user.lng, default_addr = info
                if payload.delivery_address is None:
                    user.delivery_address = default_addr
    if payload.delivery_address is not None:
        user.delivery_address = payload.delivery_address.strip() or None
    if payload.lat is not None:
        user.lat = payload.lat
    if payload.lng is not None:
        user.lng = payload.lng
    if payload.diet is not None:
        user.diet = normalize_diet(payload.diet)
    if payload.allergens is not None:
        user.allergens = normalize_allergens(payload.allergens)
    if payload.default_budget is not None:
        user.default_budget = payload.default_budget

    db.add(user)
    db.commit()
    db.refresh(user)
    return UserProfile.model_validate(user)
