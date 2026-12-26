"""Order preview (confirmation token issuance), atomic order placement, tracking, and cancellation."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from backend.app.auth.security import generate_confirmation_token, hash_token
from backend.app.config import get_settings
from backend.app.guardrails.policies import (
    check_dish_for_user,
    requires_high_value_confirmation,
)
from backend.app.models import (
    Cart,
    Order,
    OrderConfirmation,
    OrderItem,
    OrderStatusEvent,
    Restaurant,
    User,
    utcnow,
)
from backend.app.schemas.commerce import OrderOut, OrderPreviewOut
from backend.app.services.cart_service import (
    compute_cart_snapshot_hash,
    get_or_create_cart,
    invalidate_active_confirmations,
    serialize_cart,
)
from backend.app.services.eta import calculate_delivery_fee, calculate_eta

ORDER_LIFECYCLE = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
CANCELLABLE_STATUSES = {"PLACED", "ACCEPTED"}


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _serialize_order(order: Order) -> OrderOut:
    rest = order.restaurant
    return OrderOut(
        id=order.id,
        restaurant_id=order.restaurant_id,
        restaurant_name=rest.name if rest else order.restaurant_id,
        restaurant_city=rest.city if rest else "",
        restaurant_cuisine=rest.cuisine if rest else "",
        status=order.status,
        subtotal=order.subtotal,
        delivery_fee=order.delivery_fee,
        total_amount=order.total_amount,
        distance_km=order.distance_km,
        eta_minutes=order.eta_minutes,
        delivery_address=order.delivery_address,
        restaurant_lat=rest.lat if rest else None,
        restaurant_lng=rest.lng if rest else None,
        delivery_lat=order.delivery_lat,
        delivery_lng=order.delivery_lng,
        simulated_route=True,
        high_value_confirmed=order.high_value_confirmed,
        cancellation_reason=order.cancellation_reason,
        items=order.items,
        events=order.events,
        created_at=order.created_at,
        updated_at=order.updated_at,
    )


def preview_order(db: Session, user: User) -> OrderPreviewOut:
    settings = get_settings()
    cart = get_or_create_cart(db, user)

    if not cart.items or not cart.restaurant_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your cart is empty. Add at least one item before previewing an order.",
        )

    restaurant = db.get(Restaurant, cart.restaurant_id)
    if restaurant is None or not restaurant.is_open:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"'{restaurant.name if restaurant else cart.restaurant_id}' is currently closed and cannot accept orders.",
        )

    # Re-validate every item against user's current diet & allergen profile
    violations: List[str] = []
    for item in cart.items:
        safety = check_dish_for_user(item.dish, user)
        if not safety.safe:
            violations.extend(safety.reasons)
    if violations:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Cart contains unsafe items for your profile: " + " ".join(violations),
        )

    if user.lat is None or user.lng is None or not user.delivery_address:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Delivery address and coordinates are required before previewing and placing an order.",
        )

    cart_view = serialize_cart(db, user, cart)
    max_prep = max(item.dish.prep_minutes for item in cart.items)
    eta = calculate_eta(restaurant.lat, restaurant.lng, user.lat, user.lng, prep_minutes=max_prep)
    snapshot_hash = compute_cart_snapshot_hash(cart)
    requires_hv = requires_high_value_confirmation(
        cart_view.total_amount, settings.high_value_threshold_inr
    )

    # Invalidate older pending confirmations so only the latest preview token is valid
    invalidate_active_confirmations(db, cart.id)

    raw_token, token_hash = generate_confirmation_token()
    now = utcnow()
    expires_at = now + timedelta(seconds=settings.confirmation_ttl_seconds)

    confirmation = OrderConfirmation(
        token_hash=token_hash,
        user_id=user.id,
        cart_id=cart.id,
        cart_version=cart.version,
        cart_snapshot_hash=snapshot_hash,
        restaurant_id=restaurant.id,
        subtotal=cart_view.subtotal,
        delivery_fee=cart_view.delivery_fee,
        total_amount=cart_view.total_amount,
        eta_minutes=eta.eta_minutes,
        distance_km=eta.distance_km,
        delivery_address=user.delivery_address,
        requires_high_value_confirm=requires_hv,
        expires_at=expires_at,
    )
    db.add(confirmation)
    db.commit()

    if requires_hv:
        prompt = (
            f"This order totals ₹{cart_view.total_amount}, which exceeds ₹{settings.high_value_threshold_inr}. "
            "Please explicitly confirm BOTH the order and the high-value total to place it."
        )
    else:
        prompt = (
            f"Please confirm to place your order from {restaurant.name} for ₹{cart_view.total_amount} "
            f"(ETA ~{eta.eta_minutes} mins)."
        )

    return OrderPreviewOut(
        confirmation_id=raw_token,
        expires_at=expires_at,
        expires_in_seconds=settings.confirmation_ttl_seconds,
        cart_version=cart.version,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        restaurant_city=restaurant.city,
        items=cart_view.items,
        subtotal=cart_view.subtotal,
        delivery_fee=cart_view.delivery_fee,
        total_amount=cart_view.total_amount,
        distance_km=eta.distance_km,
        eta_minutes=eta.eta_minutes,
        eta_status=eta.eta_status,
        delivery_address=user.delivery_address,
        requires_high_value_confirm=requires_hv,
        high_value_threshold_inr=settings.high_value_threshold_inr,
        exceeds_user_budget=cart_view.exceeds_user_budget,
        user_budget=user.default_budget,
        diet_and_allergen_status="verified_safe",
        confirmation_prompt=prompt,
    )


def place_order(
    db: Session,
    user: User,
    *,
    confirmation_id: str,
    confirm_high_value: bool = False,
) -> OrderOut:
    """Transaction-safe order placement enforcing cryptographic confirmation binding and all guardrails."""
    settings = get_settings()
    if not confirmation_id or not confirmation_id.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing confirmation_id. Call preview_order first and obtain explicit user confirmation.",
        )

    token_hash = hash_token(confirmation_id.strip())
    confirmation = db.scalar(
        select(OrderConfirmation).where(OrderConfirmation.token_hash == token_hash)
    )
    if confirmation is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid confirmation_id. Please run preview_order again.",
        )

    if confirmation.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This confirmation_id does not belong to the authenticated user.",
        )

    now = utcnow()
    if confirmation.used_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This confirmation_id has already been used.",
        )
    if confirmation.invalidated_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This confirmation_id was invalidated because the cart was modified. Please preview the order again.",
        )
    if _ensure_utc(confirmation.expires_at) <= now:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="This confirmation_id has expired. Please run preview_order again.",
        )

    cart = get_or_create_cart(db, user)
    if cart.id != confirmation.cart_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This confirmation_id belongs to a different cart.",
        )
    if not cart.items or not cart.restaurant_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your cart is empty.",
        )
    if cart.version != confirmation.cart_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cart has been modified since preview_order. Please preview the order again.",
        )

    snapshot_hash = compute_cart_snapshot_hash(cart)
    if snapshot_hash != confirmation.cart_snapshot_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cart contents or prices changed since preview_order. Please preview again.",
        )

    restaurant = db.get(Restaurant, cart.restaurant_id)
    if restaurant is None or not restaurant.is_open:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"'{restaurant.name if restaurant else cart.restaurant_id}' is closed and cannot accept orders.",
        )

    # Re-check safety and totals right before placing
    subtotal = 0
    max_prep = 0
    for item in cart.items:
        safety = check_dish_for_user(item.dish, user)
        if not safety.safe:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Order blocked by safety guardrail: " + " ".join(safety.reasons),
            )
        subtotal += item.dish.price * item.quantity
        max_prep = max(max_prep, item.dish.prep_minutes)

    delivery_fee = calculate_delivery_fee(subtotal)
    total_amount = subtotal + delivery_fee
    if total_amount != confirmation.total_amount:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Order total changed since preview_order. Please preview again.",
        )

    requires_hv = requires_high_value_confirmation(total_amount, settings.high_value_threshold_inr)
    if (requires_hv or confirmation.requires_high_value_confirm) and not confirm_high_value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Order total ₹{total_amount} exceeds ₹{settings.high_value_threshold_inr}. "
                "Explicit high-value confirmation (confirm_high_value=true) is required."
            ),
        )

    if user.lat is None or user.lng is None or not user.delivery_address:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Delivery address and coordinates are required to place an order.",
        )

    eta = calculate_eta(restaurant.lat, restaurant.lng, user.lat, user.lng, prep_minutes=max_prep)

    # Atomic conditional consume prevents replay / concurrent double-order race conditions
    claim = db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.id == confirmation.id,
            OrderConfirmation.user_id == user.id,
            OrderConfirmation.used_at.is_(None),
            OrderConfirmation.invalidated_at.is_(None),
            OrderConfirmation.expires_at > now,
        )
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )
    if claim.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Confirmation token was already used, invalidated, or expired.",
        )

    order = Order(
        user_id=user.id,
        restaurant_id=restaurant.id,
        confirmation_id=confirmation.id,
        status="PLACED",
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        total_amount=total_amount,
        eta_minutes=eta.eta_minutes,
        distance_km=eta.distance_km,
        delivery_address=user.delivery_address,
        delivery_lat=user.lat,
        delivery_lng=user.lng,
        high_value_confirmed=bool(requires_hv and confirm_high_value),
    )
    db.add(order)
    db.flush()

    for item in cart.items:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item.dish.id,
                dish_name=item.dish.name,
                veg_type=item.dish.veg_type,
                quantity=item.quantity,
                unit_price=item.dish.price,
                line_total=item.dish.price * item.quantity,
            )
        )

    db.add(
        OrderStatusEvent(
            order_id=order.id,
            status="PLACED",
            note=f"Order placed with {restaurant.name}.",
        )
    )

    # Clear cart and bump version
    for item in list(cart.items):
        db.delete(item)
    cart.restaurant_id = None
    cart.version += 1
    cart.updated_at = now

    db.commit()

    return get_order(db, user, order.id)


def list_orders(db: Session, user: User) -> List[OrderOut]:
    orders = db.scalars(
        select(Order)
        .options(
            selectinload(Order.restaurant),
            selectinload(Order.items),
            selectinload(Order.events),
        )
        .where(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
    ).all()
    return [_serialize_order(o) for o in orders]


def get_order(db: Session, user: User, order_id: str) -> OrderOut:
    order = db.scalar(
        select(Order)
        .options(
            selectinload(Order.restaurant),
            selectinload(Order.items),
            selectinload(Order.events),
        )
        .where(Order.id == order_id.strip())
        .execution_options(populate_existing=True)
    )
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order '{order_id}' not found.",
        )
    if order.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this order.",
        )
    return _serialize_order(order)


def cancel_order(db: Session, user: User, order_id: str, reason: str = "Cancelled by user") -> OrderOut:
    order = db.scalar(
        select(Order)
        .options(
            selectinload(Order.restaurant),
            selectinload(Order.items),
            selectinload(Order.events),
        )
        .where(Order.id == order_id.strip())
    )
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order '{order_id}' not found.",
        )
    if order.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to cancel this order.",
        )
    if order.status == "CANCELLED":
        return _serialize_order(order)
    if order.status not in CANCELLABLE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Order '{order.id}' cannot be cancelled once status is '{order.status}'.",
        )

    order.status = "CANCELLED"
    order.cancellation_reason = reason or "Cancelled by user"
    order.updated_at = utcnow()
    db.add(
        OrderStatusEvent(
            order_id=order.id,
            status="CANCELLED",
            note=order.cancellation_reason,
        )
    )
    db.commit()
    return get_order(db, user, order.id)


def advance_order_status(db: Session, order: Order) -> bool:
    """Advance an active order one step along the lifecycle. Returns True if changed."""
    if order.status not in ORDER_LIFECYCLE:
        return False
    idx = ORDER_LIFECYCLE.index(order.status)
    if idx >= len(ORDER_LIFECYCLE) - 1:
        return False

    next_status = ORDER_LIFECYCLE[idx + 1]
    notes = {
        "ACCEPTED": "Restaurant accepted your order and is queuing preparation.",
        "PREPARING": "Kitchen is freshly preparing your dishes.",
        "OUT_FOR_DELIVERY": "Delivery partner picked up your order and is on the way.",
        "DELIVERED": "Order delivered! Enjoy your meal.",
    }
    order.status = next_status
    order.updated_at = utcnow()
    db.add(
        OrderStatusEvent(
            order_id=order.id,
            status=next_status,
            note=notes.get(next_status, f"Status updated to {next_status}."),
        )
    )
    return True
