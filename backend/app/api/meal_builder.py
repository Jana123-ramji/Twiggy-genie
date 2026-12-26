"""Feature 1 API routes: Genie Smart Meal Builder."""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.auth.deps import get_current_user
from backend.app.database import get_db
from backend.app.models import User
from backend.app.services.meal_builder_service import (
    apply_meal_to_cart,
    build_smart_meal,
    get_swap_alternatives,
    recalculate_meal,
)

router = APIRouter(prefix="/api/meal-builder", tags=["Smart Meal Builder"])


class MealBuildRequest(BaseModel):
    budget: int = Field(ge=50, le=20000)
    meal_type: str = Field(default="dinner")
    cuisine: Optional[str] = None
    min_spice: Optional[int] = Field(default=None, ge=0, le=5)
    max_spice: Optional[int] = Field(default=None, ge=0, le=5)
    people: int = Field(default=1, ge=1, le=12)
    include_dessert: bool = False
    jain_only: bool = False
    optimization: str = Field(default="best_budget")


class MealItemEntry(BaseModel):
    dish_id: str
    quantity: int = Field(ge=0, le=50)


class MealRecalcRequest(BaseModel):
    restaurant_id: str
    items: List[MealItemEntry]
    budget: int = Field(ge=50, le=20000)
    optimization: str = "best_budget"


class MealApplyCartRequest(BaseModel):
    restaurant_id: str
    items: List[MealItemEntry]
    replace_cart: bool = True


class SwapAlternativesRequest(BaseModel):
    restaurant_id: str
    exclude_dish_ids: List[str] = Field(default_factory=list)
    max_price: Optional[int] = Field(default=None, gt=0)
    jain_only: bool = False


@router.post("/build")
def build_meal(
    payload: MealBuildRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return build_smart_meal(
        db,
        user,
        budget=payload.budget,
        meal_type=payload.meal_type,
        cuisine=payload.cuisine,
        min_spice=payload.min_spice,
        max_spice=payload.max_spice,
        people=payload.people,
        include_dessert=payload.include_dessert,
        jain_only=payload.jain_only,
        optimization=payload.optimization,
    )


@router.post("/swap-options")
def swap_options(
    payload: SwapAlternativesRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    alts = get_swap_alternatives(
        db,
        user,
        restaurant_id=payload.restaurant_id,
        exclude_dish_ids=payload.exclude_dish_ids,
        max_price=payload.max_price,
        jain_only=payload.jain_only,
    )
    return {"alternatives": alts}


@router.post("/recalculate")
def recalc_meal(
    payload: MealRecalcRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return recalculate_meal(
        db,
        user,
        restaurant_id=payload.restaurant_id,
        items=[i.model_dump() for i in payload.items],
        budget=payload.budget,
        optimization=payload.optimization,
    )


@router.post("/add-to-cart")
def add_meal_to_cart(
    payload: MealApplyCartRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    cart = apply_meal_to_cart(
        db,
        user,
        restaurant_id=payload.restaurant_id,
        items=[i.model_dump() for i in payload.items],
        replace_cart=payload.replace_cart,
    )
    return {"cart": cart, "requires_confirmation": True}
