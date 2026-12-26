"""Feature 2 API routes: Food DNA Personal AI Taste Profile & Order Again."""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.auth.deps import get_current_user
from backend.app.database import get_db
from backend.app.models import User
from backend.app.services.food_dna_service import (
    clear_learned_preferences,
    get_food_dna_profile,
    get_personalized_recommendations,
    order_again_to_cart,
    set_dish_feedback,
    update_taste_preferences,
)

router = APIRouter(prefix="/api", tags=["Food DNA"])


class TasteUpdateRequest(BaseModel):
    memory_enabled: Optional[bool] = None
    preferred_cuisines: Optional[List[str]] = None
    preferred_spice: Optional[int] = Field(default=None, ge=0, le=5)
    preferred_meal_times: Optional[List[str]] = None


class DishFeedbackRequest(BaseModel):
    dish_id: str
    sentiment: str = Field(pattern="^(like|dislike|neutral)$")


@router.get("/food-dna")
def get_dna(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return get_food_dna_profile(db, user)


@router.patch("/food-dna")
def patch_dna(
    payload: TasteUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return update_taste_preferences(
        db,
        user,
        memory_enabled=payload.memory_enabled,
        preferred_cuisines=payload.preferred_cuisines,
        preferred_spice=payload.preferred_spice,
        preferred_meal_times=payload.preferred_meal_times,
    )


@router.post("/food-dna/feedback")
def dish_feedback(
    payload: DishFeedbackRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return set_dish_feedback(db, user, dish_id=payload.dish_id, sentiment=payload.sentiment)


@router.delete("/food-dna/learned")
def delete_learned(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return clear_learned_preferences(db, user)


@router.get("/food-dna/recommendations")
def recommendations(
    limit: int = Query(default=8, ge=1, le=24),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return get_personalized_recommendations(db, user, limit=limit)


@router.post("/orders/{order_id}/order-again")
def order_again(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return order_again_to_cart(db, user, order_id)
