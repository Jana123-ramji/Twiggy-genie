"""Cart management service with strict server-side diet/allergen/availability checks and confirmation invalidation."""
from __future__ import annotations

import hashlib
import json
from typing import List

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from backend.app.config import get_settings
from backend.app.guardrails.policies import (
    check_dish_for_user,
    requires_high_value_confirmation,
)
from backend.app.models import Cart, CartItem, Dish, OrderConfirmation, Restaurant, User, utcnow
from backend.app.schemas.commerce import CartItemOut, CartOut
from backend.app.services.eta import calculate_delivery_fee, calculate_eta


def get_or_create_cart(db: Session, user: User, *, refresh: bool = False) -> Cart:
    stmt = (
        select(Cart)
        .options(selectinload(Cart.items).selectinload(CartItem.dish), selectinload(Cart.restaurant))
        .where(Cart.user_id == user.id)
    )
    if refresh:
        stmt = stmt.execution_options(populate_existing=True)
    cart = db.scalar(stmt)
    if cart is None:
        cart = Cart(user_id=user.id, version=1)
        db.add(cart)
        db.commit()
        cart = db.scalar(
            select(Cart)
            .options(selectinload(Cart.items).selectinload(CartItem.dish), selectinload(Cart.restaurant))
            .where(Cart.user_id == user.id)
            .execution_options(populate_existing=True)
        )
    assert cart is not None
    return cart


def invalidate_active_confirmations(db: Session, cart_id: str) -> None:
    """Invalidate every unused confirmation bound to this cart whenever contents change."""
    db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.cart_id == cart_id,
            OrderConfirmation.used_at.is_(None),
            OrderConfirmation.invalidated_at.is_(None),
        )
        .values(invalidated_at=utcnow())
        .execution_options(synchronize_session=False)
    )


def compute_cart_snapshot_hash(cart: Cart) -> str:
    payload = {
        "cart_id": cart.id,
        "restaurant_id": cart.restaurant_id,
        "items": sorted(
            [
                {
                    "dish_id": item.dish_id,
                    "quantity": item.quantity,
                    "unit_price": item.dish.price if item.dish else item.unit_price,
                }
                for item in cart.items
            ],
            key=lambda x: x["dish_id"],
        ),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def serialize_cart(db: Session, user: User, cart: Cart | None = None) -> CartOut:
    settings = get_settings()
    if cart is None:
        cart = get_or_create_cart(db, user)

    items_out: List[CartItemOut] = []
    warnings: List[str] = []
    subtotal = 0
    item_count = 0
    max_prep = 0
    all_safe = True

    for item in cart.items:
        dish = item.dish
        if dish is None:
            continue
        safety = check_dish_for_user(dish, user)
        if not safety.safe:
            all_safe = False
            warnings.extend(safety.reasons)

        line_total = dish.price * item.quantity
        subtotal += line_total
        item_count += item.quantity
        max_prep = max(max_prep, dish.prep_minutes)

        items_out.append(
            CartItemOut(
                dish_id=dish.id,
                dish_name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                spice_level=dish.spice_level,
                allergens=list(dish.allergens or []),
                prep_minutes=dish.prep_minutes,
                quantity=item.quantity,
                unit_price=dish.price,
                line_total=line_total,
                safe_for_user=safety.safe,
                safety_notes=safety.reasons,
            )
        )

    delivery_fee = calculate_delivery_fee(subtotal)
    total_amount = subtotal + delivery_fee

    rest = cart.restaurant
    distance_km = None
    eta_minutes = None
    eta_status = "ok"
    if rest is not None and items_out:
        if not rest.is_open:
            warnings.append(f"'{rest.name}' is currently closed and cannot accept orders.")
        eta = calculate_eta(rest.lat, rest.lng, user.lat, user.lng, prep_minutes=max_prep)
        distance_km = eta.distance_km
        eta_minutes = eta.eta_minutes
        eta_status = eta.eta_status
        if eta.eta_status == "coordinates_required" and eta.message:
            warnings.append(eta.message)

    high_value = requires_high_value_confirmation(total_amount, settings.high_value_threshold_inr)
    exceeds_budget = bool(user.default_budget is not None and total_amount > user.default_budget)
    if exceeds_budget:
        warnings.append(
            f"Cart total ₹{total_amount} exceeds your saved budget of ₹{user.default_budget}."
        )

    return CartOut(
        cart_id=cart.id,
        version=cart.version,
        restaurant_id=rest.id if rest else None,
        restaurant_name=rest.name if rest else None,
        restaurant_cuisine=rest.cuisine if rest else None,
        restaurant_is_open=rest.is_open if rest else None,
        items=items_out,
        item_count=item_count,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        total_amount=total_amount,
        distance_km=distance_km,
        eta_minutes=eta_minutes,
        eta_status=eta_status,
        requires_high_value_confirm=high_value,
        high_value_threshold_inr=settings.high_value_threshold_inr,
        all_items_safe=all_safe,
        validation_warnings=warnings,
        exceeds_user_budget=exceeds_budget,
        user_budget=user.default_budget,
    )


def add_item_to_cart(
    db: Session,
    user: User,
    *,
    dish_id: str,
    quantity: int = 1,
    replace_cart: bool = False,
) -> CartOut:
    if quantity < 1 or quantity > 50:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Quantity must be between 1 and 50.",
        )

    did = dish_id.strip().upper()
    dish = db.scalar(
        select(Dish).options(selectinload(Dish.restaurant)).where(Dish.id == did)
    )
    if dish is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dish '{dish_id}' not found.",
        )

    restaurant = dish.restaurant
    if restaurant is None or not restaurant.is_open:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Restaurant '{restaurant.name if restaurant else dish.restaurant_id}' is currently closed and cannot accept orders.",
        )

    # Mandatory M5 server-side diet & allergen check
    safety = check_dish_for_user(dish, user)
    if not safety.safe:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=" ".join(safety.reasons),
        )

    cart = get_or_create_cart(db, user)

    if cart.restaurant_id and cart.restaurant_id != restaurant.id and cart.items:
        if not replace_cart:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Your cart already contains items from '{cart.restaurant.name if cart.restaurant else cart.restaurant_id}'. "
                    "Clear the cart or pass replace_cart=true to switch restaurants."
                ),
            )
        for existing_item in list(cart.items):
            db.delete(existing_item)
        cart.items.clear()
        db.flush()

    cart.restaurant_id = restaurant.id
    existing = next((ci for ci in cart.items if ci.dish_id == dish.id), None)
    if existing is not None:
        new_qty = existing.quantity + quantity
        if new_qty > 50:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Maximum quantity per dish is 50.",
            )
        existing.quantity = new_qty
        existing.unit_price = dish.price
    else:
        db.add(
            CartItem(
                cart_id=cart.id,
                dish_id=dish.id,
                quantity=quantity,
                unit_price=dish.price,
            )
        )

    cart.version += 1
    cart.updated_at = utcnow()
    invalidate_active_confirmations(db, cart.id)
    db.commit()

    refreshed = get_or_create_cart(db, user, refresh=True)
    return serialize_cart(db, user, refreshed)


def update_cart_item_quantity(
    db: Session,
    user: User,
    *,
    dish_id: str,
    quantity: int,
) -> CartOut:
    if quantity < 0 or quantity > 50:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Quantity must be between 0 and 50.",
        )

    cart = get_or_create_cart(db, user)
    did = dish_id.strip().upper()
    existing = next((ci for ci in cart.items if ci.dish_id == did), None)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dish '{dish_id}' is not in your cart.",
        )

    if quantity == 0:
        db.delete(existing)
        db.flush()
    else:
        # Re-validate safety on quantity update (in case user updated diet/allergens)
        safety = check_dish_for_user(existing.dish, user)
        if not safety.safe:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=" ".join(safety.reasons),
            )
        if cart.restaurant is None or not cart.restaurant.is_open:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This restaurant is currently closed.",
            )
        existing.quantity = quantity
        existing.unit_price = existing.dish.price

    remaining = db.query(CartItem).filter(CartItem.cart_id == cart.id).count()
    if remaining == 0:
        cart.restaurant_id = None

    cart.version += 1
    cart.updated_at = utcnow()
    invalidate_active_confirmations(db, cart.id)
    db.commit()

    refreshed = get_or_create_cart(db, user, refresh=True)
    return serialize_cart(db, user, refreshed)


def clear_cart(db: Session, user: User) -> CartOut:
    cart = get_or_create_cart(db, user)
    for item in list(cart.items):
        db.delete(item)
    cart.restaurant_id = None
    cart.version += 1
    cart.updated_at = utcnow()
    invalidate_active_confirmations(db, cart.id)
    db.commit()
    refreshed = get_or_create_cart(db, user, refresh=True)
    return serialize_cart(db, user, refreshed)
