from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.auth.deps import get_current_user
from backend.app.database import get_db
from backend.app.models import User
from backend.app.schemas.commerce import CartAddRequest, CartOut, CartUpdateItemRequest
from backend.app.services.cart_service import (
    add_item_to_cart,
    clear_cart,
    serialize_cart,
    update_cart_item_quantity,
)

router = APIRouter(prefix="/api/cart", tags=["Cart"])


@router.get("", response_model=CartOut)
def get_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> CartOut:
    return serialize_cart(db, user)


@router.post("/items", response_model=CartOut)
def add_cart_item(
    payload: CartAddRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    return add_item_to_cart(
        db,
        user,
        dish_id=payload.dish_id,
        quantity=payload.quantity,
        replace_cart=payload.replace_cart,
    )


@router.patch("/items/{dish_id}", response_model=CartOut)
def update_item(
    dish_id: str,
    payload: CartUpdateItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    return update_cart_item_quantity(db, user, dish_id=dish_id, quantity=payload.quantity)


@router.delete("/items/{dish_id}", response_model=CartOut)
def delete_item(
    dish_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    return update_cart_item_quantity(db, user, dish_id=dish_id, quantity=0)


@router.delete("", response_model=CartOut)
def empty_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> CartOut:
    return clear_cart(db, user)
