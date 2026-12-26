"""Feature 3: Collaborative AI Group Ordering Room service.

Security & privacy rules:
  - Unguessable cryptographic invite_code (secrets.token_urlsafe).
  - Non-members cannot view or modify a room (403).
  - Participants can modify ONLY their own cart items (host cannot sneak unsafe items onto others).
  - Each participant's items are validated strictly against THAT participant's diet + allergens.
  - Sensitive allergen lists of OTHER participants are masked in shared room responses.
  - Fair integer-rounded delivery-fee split guarantees sum(contributions) == total_amount exactly.
  - Host-only preview + confirmation_id invalidated on any cart mutation + >₹2,000 high-value confirm.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.app.auth.city_coords import get_city_coords, normalize_city
from backend.app.auth.security import generate_confirmation_token, hash_token
from backend.app.config import get_settings
from backend.app.guardrails.policies import (
    evaluate_dish_safety,
    normalize_allergens,
    normalize_diet,
    requires_high_value_confirmation,
)
from backend.app.models import (
    Dish,
    GroupCartItem,
    GroupParticipant,
    GroupRoom,
    Order,
    OrderItem,
    OrderStatusEvent,
    Restaurant,
    User,
    utcnow,
)
from backend.app.services.eta import calculate_delivery_fee, calculate_eta
from backend.app.services.order_service import get_order


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _load_room(db: Session, invite_code: str, *, refresh: bool = False) -> GroupRoom:
    stmt = (
        select(GroupRoom)
        .options(
            selectinload(GroupRoom.participants),
            selectinload(GroupRoom.items).selectinload(GroupCartItem.dish),
            selectinload(GroupRoom.items).selectinload(GroupCartItem.participant),
        )
        .where(GroupRoom.invite_code == invite_code.strip())
    )
    if refresh:
        stmt = stmt.execution_options(populate_existing=True)
    room = db.scalar(stmt)
    if room is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Group order room not found.")
    return room


def _require_member(room: GroupRoom, user: User) -> GroupParticipant:
    for p in room.participants:
        if p.user_id == user.id:
            return p
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Join this group room first to access it.")


def _invalidate_room_confirmation(room: GroupRoom) -> None:
    room.confirmation_token_hash = None
    room.confirmation_version = None
    room.confirmation_total = None
    room.confirmation_expires_at = None
    room.version += 1
    room.updated_at = utcnow()


def _split_delivery_fee(delivery_fee: int, subtotals: Dict[str, int]) -> Dict[str, int]:
    """Allocate shared delivery fee fairly so integer shares sum EXACTLY to delivery_fee."""
    active = [pid for pid, sub in subtotals.items() if sub > 0]
    shares = {pid: 0 for pid in subtotals}
    if not active or delivery_fee <= 0:
        return shares

    base = delivery_fee // len(active)
    rem = delivery_fee % len(active)
    for idx, pid in enumerate(active):
        shares[pid] = base + (1 if idx < rem else 0)
    return shares


def serialize_room(db: Session, room: GroupRoom, viewer: User) -> Dict[str, Any]:
    _require_member(room, viewer)
    rest = db.get(Restaurant, room.restaurant_id) if room.restaurant_id else None

    subtotals: Dict[str, int] = {p.id: 0 for p in room.participants}
    items_out: List[Dict[str, Any]] = []
    max_prep = 0

    for item in room.items:
        dish = item.dish
        if dish is None:
            continue
        live_price = dish.price
        line_total = live_price * item.quantity
        subtotals[item.participant_id] = subtotals.get(item.participant_id, 0) + line_total
        max_prep = max(max_prep, dish.prep_minutes)
        items_out.append(
            {
                "id": item.id,
                "participant_id": item.participant_id,
                "participant_name": item.participant.display_name if item.participant else "Member",
                "is_mine": bool(item.participant and item.participant.user_id == viewer.id),
                "dish_id": dish.id,
                "dish_name": dish.name,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "quantity": item.quantity,
                "unit_price": live_price,
                "line_total": line_total,
            }
        )

    total_subtotal = sum(subtotals.values())
    delivery_fee = calculate_delivery_fee(total_subtotal)
    total_amount = total_subtotal + delivery_fee
    fee_shares = _split_delivery_fee(delivery_fee, subtotals)

    eta_minutes = None
    distance_km = None
    if rest is not None and items_out:
        eta = calculate_eta(rest.lat, rest.lng, room.lat, room.lng, prep_minutes=max_prep)
        eta_minutes = eta.eta_minutes
        distance_km = eta.distance_km

    participants_out = []
    for p in room.participants:
        is_self = p.user_id == viewer.id
        p_sub = subtotals.get(p.id, 0)
        p_fee = fee_shares.get(p.id, 0)
        participants_out.append(
            {
                "id": p.id,
                "display_name": p.display_name,
                "is_host": p.user_id == room.host_user_id,
                "is_self": is_self,
                "diet": p.diet,
                # Privacy: mask other participants' allergen lists; show count only
                "allergens": list(p.allergens or []) if is_self else [],
                "allergen_count": len(p.allergens or []),
                "budget": p.budget,
                "is_ready": p.is_ready,
                "food_subtotal": p_sub,
                "delivery_share": p_fee,
                "estimated_total": p_sub + p_fee,
                "within_personal_budget": (p_sub + p_fee) <= p.budget,
            }
        )

    settings = get_settings()
    return {
        "id": room.id,
        "invite_code": room.invite_code,
        "name": room.name,
        "is_host": room.host_user_id == viewer.id,
        "city": room.city,
        "delivery_address": room.delivery_address,
        "restaurant_id": room.restaurant_id,
        "restaurant_name": rest.name if rest else None,
        "restaurant_cuisine": rest.cuisine if rest else None,
        "restaurant_is_open": rest.is_open if rest else None,
        "group_budget": room.group_budget,
        "status": room.status,
        "version": room.version,
        "subtotal": total_subtotal,
        "delivery_fee": delivery_fee,
        "total_amount": total_amount,
        "remaining_budget": room.group_budget - total_amount,
        "within_group_budget": total_amount <= room.group_budget,
        "requires_high_value_confirm": requires_high_value_confirmation(total_amount, settings.high_value_threshold_inr),
        "eta_minutes": eta_minutes,
        "distance_km": distance_km,
        "order_id": room.order_id,
        "participants": participants_out,
        "items": items_out,
        "all_ready": bool(participants_out) and all(p["is_ready"] for p in participants_out),
    }


def list_my_rooms(db: Session, user: User) -> List[Dict[str, Any]]:
    rooms = db.scalars(
        select(GroupRoom)
        .join(GroupParticipant, GroupParticipant.room_id == GroupRoom.id)
        .options(
            selectinload(GroupRoom.participants),
            selectinload(GroupRoom.items).selectinload(GroupCartItem.dish),
            selectinload(GroupRoom.items).selectinload(GroupCartItem.participant),
        )
        .where(GroupParticipant.user_id == user.id)
        .order_by(GroupRoom.updated_at.desc())
        .limit(20)
    ).all()
    return [serialize_room(db, r, user) for r in rooms]


def create_group_room(
    db: Session,
    host: User,
    *,
    name: str,
    group_budget: int,
    city: Optional[str] = None,
    delivery_address: Optional[str] = None,
    host_personal_budget: Optional[int] = None,
) -> Dict[str, Any]:
    room_city = normalize_city(city or host.city)
    coords = get_city_coords(room_city)
    lat = host.lat if (host.lat is not None and room_city.lower() == host.city.lower()) else (coords[0] if coords else 12.9716)
    lng = host.lng if (host.lng is not None and room_city.lower() == host.city.lower()) else (coords[1] if coords else 77.5946)
    address = (delivery_address or "").strip() or host.delivery_address or (coords[2] if coords else f"{room_city}, India")

    invite_code = f"GRP-{secrets.token_urlsafe(8).replace('-', '').replace('_', '')[:10].upper()}"
    room = GroupRoom(
        invite_code=invite_code,
        name=name.strip(),
        host_user_id=host.id,
        city=room_city,
        delivery_address=address,
        lat=lat,
        lng=lng,
        group_budget=max(100, int(group_budget)),
        status="OPEN",
        version=1,
    )
    db.add(room)
    db.flush()

    db.add(
        GroupParticipant(
            room_id=room.id,
            user_id=host.id,
            display_name=host.name,
            diet=normalize_diet(host.diet),
            allergens=normalize_allergens(host.allergens),
            budget=host_personal_budget or min(host.default_budget or 400, group_budget),
            is_ready=False,
        )
    )
    db.commit()
    return serialize_room(db, _load_room(db, invite_code, refresh=True), host)


def join_group_room(
    db: Session,
    user: User,
    invite_code: str,
    *,
    display_name: Optional[str] = None,
    diet: Optional[str] = None,
    allergens: Optional[List[str]] = None,
    budget: Optional[int] = None,
) -> Dict[str, Any]:
    room = _load_room(db, invite_code)
    if room.status != "OPEN":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Group room is '{room.status}' and closed for joining.")

    existing = next((p for p in room.participants if p.user_id == user.id), None)
    # Never relax the user's authoritative profile diet/allergens — merge allergens strictly!
    merged_allergens = normalize_allergens(list(user.allergens or []) + list(allergens or []))
    effective_diet = normalize_diet(diet) if diet else normalize_diet(user.diet)
    diet_rank = {"jain": 0, "veg": 1, "eggetarian": 2, "nonveg": 3}
    if diet_rank[effective_diet] > diet_rank[normalize_diet(user.diet)]:
        effective_diet = normalize_diet(user.diet)

    if existing is None:
        db.add(
            GroupParticipant(
                room_id=room.id,
                user_id=user.id,
                display_name=(display_name or user.name).strip()[:80],
                diet=effective_diet,
                allergens=merged_allergens,
                budget=budget or user.default_budget or 300,
                is_ready=False,
            )
        )
    else:
        if display_name:
            existing.display_name = display_name.strip()[:80]
        existing.diet = effective_diet
        existing.allergens = merged_allergens
        if budget is not None:
            existing.budget = max(50, int(budget))
    room.version += 1
    room.updated_at = utcnow()
    db.commit()
    return serialize_room(db, _load_room(db, invite_code, refresh=True), user)


def get_group_room(db: Session, user: User, invite_code: str) -> Dict[str, Any]:
    room = _load_room(db, invite_code)
    return serialize_room(db, room, user)


def set_participant_ready(db: Session, user: User, invite_code: str, is_ready: bool) -> Dict[str, Any]:
    room = _load_room(db, invite_code)
    me = _require_member(room, user)
    me.is_ready = bool(is_ready)
    room.version += 1
    room.updated_at = utcnow()
    db.commit()
    return serialize_room(db, _load_room(db, invite_code, refresh=True), user)


def add_group_item(
    db: Session,
    user: User,
    invite_code: str,
    *,
    dish_id: str,
    quantity: int = 1,
) -> Dict[str, Any]:
    room = _load_room(db, invite_code)
    if room.status != "OPEN":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Group order is already finalized.")
    me = _require_member(room, user)
    if quantity < 1 or quantity > 30:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Quantity must be between 1 and 30.")

    dish = db.scalar(select(Dish).options(selectinload(Dish.restaurant)).where(Dish.id == dish_id.strip().upper()))
    if dish is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Dish '{dish_id}' not found.")
    if dish.restaurant is None or not dish.restaurant.is_open:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Selected restaurant is currently closed.")

    # Strict per-participant diet & allergen validation (never using another member's profile)
    combined_allergens = normalize_allergens(list(user.allergens or []) + list(me.allergens or []))
    safety = evaluate_dish_safety(dish, diet=me.diet, user_allergens=combined_allergens)
    if not safety.safe:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=" ".join(safety.reasons))

    if room.restaurant_id and room.restaurant_id != dish.restaurant_id and room.items:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Group order already has items from another restaurant. All group dishes must come from the same restaurant.",
        )

    room.restaurant_id = dish.restaurant_id
    existing = next((i for i in room.items if i.participant_id == me.id and i.dish_id == dish.id), None)
    if existing:
        existing.quantity = min(30, existing.quantity + quantity)
        existing.unit_price = dish.price
    else:
        db.add(
            GroupCartItem(
                room_id=room.id,
                participant_id=me.id,
                dish_id=dish.id,
                quantity=quantity,
                unit_price=dish.price,
            )
        )
    me.is_ready = False
    _invalidate_room_confirmation(room)
    db.commit()
    return serialize_room(db, _load_room(db, invite_code, refresh=True), user)


def update_group_item(
    db: Session,
    user: User,
    invite_code: str,
    *,
    item_id: str,
    quantity: int,
) -> Dict[str, Any]:
    room = _load_room(db, invite_code)
    if room.status != "OPEN":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Group order is already finalized.")
    me = _require_member(room, user)
    target = next((i for i in room.items if i.id == item_id), None)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Group cart item not found.")
    if target.participant_id != me.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only modify your own items.")

    if quantity <= 0:
        db.delete(target)
        db.flush()
    else:
        target.quantity = min(30, quantity)
        target.unit_price = target.dish.price

    remaining = db.query(GroupCartItem).filter(GroupCartItem.room_id == room.id).count()
    if remaining == 0:
        room.restaurant_id = None
    _invalidate_room_confirmation(room)
    db.commit()
    return serialize_room(db, _load_room(db, invite_code, refresh=True), user)


def suggest_group_meal(db: Session, user: User, invite_code: str) -> Dict[str, Any]:
    """AI/Deterministic group meal builder: picks ONE restaurant serving EVERY participant's individual diet/allergens/budget."""
    room = _load_room(db, invite_code)
    if room.status != "OPEN":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Group order is already finalized.")
    _require_member(room, user)

    rests = db.scalars(
        select(Restaurant)
        .options(selectinload(Restaurant.dishes))
        .where(Restaurant.is_open.is_(True), Restaurant.city.ilike(room.city))
    ).all()

    best_rest = None
    best_picks: List[tuple[GroupParticipant, Dish]] = []
    best_total = 10**9

    for rest in rests:
        picks: List[tuple[GroupParticipant, Dish]] = []
        running = 0
        ok = True
        for p in room.participants:
            safe_dishes = [
                d for d in rest.dishes
                if evaluate_dish_safety(d, diet=p.diet, user_allergens=p.allergens or []).safe
                and d.price <= p.budget
            ]
            if not safe_dishes:
                ok = False
                break
            safe_dishes.sort(key=lambda d: (-d.rating, d.price))
            chosen = safe_dishes[0]
            picks.append((p, chosen))
            running += chosen.price
        if not ok:
            continue
        total_with_fee = running + calculate_delivery_fee(running)
        if total_with_fee > room.group_budget:
            continue
        if total_with_fee < best_total or best_rest is None:
            best_rest = rest
            best_picks = picks
            best_total = total_with_fee

    if best_rest is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="No single open restaurant in this city satisfies every participant's individual diet, allergens, and budgets.",
        )

    # Replace group items cleanly with the verified suggested meal
    for existing in list(room.items):
        db.delete(existing)
    db.flush()
    room.restaurant_id = best_rest.id
    for p, d in best_picks:
        db.add(
            GroupCartItem(
                room_id=room.id,
                participant_id=p.id,
                dish_id=d.id,
                quantity=1,
                unit_price=d.price,
            )
        )
        p.is_ready = False
    _invalidate_room_confirmation(room)
    db.commit()
    return serialize_room(db, _load_room(db, invite_code, refresh=True), user)


def preview_group_order(db: Session, host: User, invite_code: str) -> Dict[str, Any]:
    settings = get_settings()
    room = _load_room(db, invite_code)
    if room.host_user_id != host.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the group host can preview and finalize checkout.")
    if room.status != "OPEN":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Room status is '{room.status}'.")
    if not room.items or not room.restaurant_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Group cart is empty.")

    rest = db.get(Restaurant, room.restaurant_id)
    if rest is None or not rest.is_open:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Restaurant is closed and cannot accept orders.")

    # Re-validate every single item against its owning participant's restrictions
    subtotal = 0
    for item in room.items:
        p = item.participant
        safety = evaluate_dish_safety(item.dish, diet=p.diet, user_allergens=p.allergens or [])
        if not safety.safe:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Blocked item for {p.display_name}: " + " ".join(safety.reasons),
            )
        subtotal += item.dish.price * item.quantity

    total = subtotal + calculate_delivery_fee(subtotal)
    if total > room.group_budget:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Group total ₹{total} exceeds the room budget of ₹{room.group_budget}.",
        )

    raw_token, token_hash = generate_confirmation_token()
    expires_at = utcnow() + timedelta(seconds=settings.confirmation_ttl_seconds)
    room.confirmation_token_hash = token_hash
    room.confirmation_version = room.version
    room.confirmation_total = total
    room.confirmation_expires_at = expires_at
    room.updated_at = utcnow()
    db.commit()

    room_view = serialize_room(db, _load_room(db, invite_code, refresh=True), host)
    return {
        "confirmation_id": raw_token,
        "expires_at": expires_at.isoformat(),
        "total_amount": total,
        "requires_high_value_confirm": requires_high_value_confirmation(total, settings.high_value_threshold_inr),
        "high_value_threshold_inr": settings.high_value_threshold_inr,
        "room": room_view,
    }


def place_group_order(
    db: Session,
    host: User,
    invite_code: str,
    *,
    confirmation_id: str,
    confirm_high_value: bool = False,
) -> Dict[str, Any]:
    settings = get_settings()
    room = _load_room(db, invite_code)
    if room.host_user_id != host.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the group host can place the group order.")
    if room.status != "OPEN":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Group order was already placed or closed.")
    if not confirmation_id or not room.confirmation_token_hash:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Run group preview_order first.")
    if hash_token(confirmation_id.strip()) != room.confirmation_token_hash:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid group confirmation_id.")
    if room.confirmation_version != room.version:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Group cart changed after preview. Please preview again.")
    if room.confirmation_expires_at is None or _ensure_utc(room.confirmation_expires_at) <= utcnow():
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Group confirmation_id expired. Please preview again.")

    rest = db.get(Restaurant, room.restaurant_id) if room.restaurant_id else None
    if rest is None or not rest.is_open:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Restaurant is closed.")

    subtotal = 0
    max_prep = 0
    for item in room.items:
        p = item.participant
        safety = evaluate_dish_safety(item.dish, diet=p.diet, user_allergens=p.allergens or [])
        if not safety.safe:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=" ".join(safety.reasons))
        subtotal += item.dish.price * item.quantity
        max_prep = max(max_prep, item.dish.prep_minutes)

    delivery_fee = calculate_delivery_fee(subtotal)
    total = subtotal + delivery_fee
    if total != room.confirmation_total:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Prices changed after preview. Please preview again.")
    requires_hv = requires_high_value_confirmation(total, settings.high_value_threshold_inr)
    if requires_hv and not confirm_high_value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Group total ₹{total} exceeds ₹{settings.high_value_threshold_inr}. Explicit high-value confirmation required.",
        )

    eta = calculate_eta(rest.lat, rest.lng, room.lat, room.lng, prep_minutes=max_prep)
    order = Order(
        user_id=host.id,
        restaurant_id=rest.id,
        confirmation_id=None,
        status="PLACED",
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        total_amount=total,
        eta_minutes=eta.eta_minutes,
        distance_km=eta.distance_km,
        delivery_address=room.delivery_address,
        delivery_lat=room.lat,
        delivery_lng=room.lng,
        high_value_confirmed=bool(requires_hv and confirm_high_value),
    )
    db.add(order)
    db.flush()

    for item in room.items:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item.dish.id,
                dish_name=f"{item.dish.name} ({item.participant.display_name})",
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
            note=f"Group order '{room.name}' ({len(room.participants)} members) placed with {rest.name}.",
        )
    )

    room.status = "PLACED"
    room.order_id = order.id
    room.confirmation_token_hash = None
    room.version += 1
    room.updated_at = utcnow()
    db.commit()

    return {
        "order": get_order(db, host, order.id).model_dump(mode="json"),
        "room": serialize_room(db, _load_room(db, invite_code, refresh=True), host),
    }
