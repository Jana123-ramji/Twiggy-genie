"""Feature 2: Food DNA — Personal AI Taste Profile, Preference Memory & Safe Order Again.

NEVER infers or overrides authoritative dietary restrictions (users.diet) or allergens (users.allergens).
Clearing learned memory NEVER deletes real order records.
"""
from __future__ import annotations

import collections
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.app.auth.city_coords import normalize_city
from backend.app.guardrails.policies import check_dish_for_user
from backend.app.models import Dish, Order, Restaurant, User, UserTastePreference, utcnow
from backend.app.services.cart_service import add_item_to_cart, clear_cart
from backend.app.services.eta import calculate_eta


def get_or_create_taste_pref(db: Session, user: User) -> UserTastePreference:
    pref = db.get(UserTastePreference, user.id)
    if pref is None:
        pref = UserTastePreference(
            user_id=user.id,
            memory_enabled=True,
            preferred_cuisines=[],
            preferred_spice=None,
            preferred_meal_times=[],
            liked_dish_ids=[],
            disliked_dish_ids=[],
        )
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


def get_food_dna_profile(db: Session, user: User) -> Dict[str, Any]:
    pref = get_or_create_taste_pref(db, user)
    orders = db.scalars(
        select(Order)
        .options(selectinload(Order.restaurant), selectinload(Order.items))
        .where(Order.user_id == user.id, Order.status != "CANCELLED")
        .order_by(Order.created_at.desc())
        .limit(50)
    ).all()

    cuisine_counts: collections.Counter[str] = collections.Counter()
    dish_counts: collections.Counter[str] = collections.Counter()
    spend_totals: List[int] = []
    spice_samples: List[int] = []

    if pref.memory_enabled:
        for o in orders:
            spend_totals.append(o.total_amount)
            if o.restaurant and o.restaurant.cuisine:
                cuisine_counts[o.restaurant.cuisine] += 1
            for item in o.items:
                dish_counts[item.dish_id] += item.quantity
                dish = db.get(Dish, item.dish_id)
                if dish is not None:
                    spice_samples.append(dish.spice_level)

    total_c = sum(cuisine_counts.values()) or 1
    inferred_cuisines = [
        {"cuisine": c, "count": cnt, "share_pct": round((cnt / total_c) * 100)}
        for c, cnt in cuisine_counts.most_common(6)
    ]

    inferred_spice = round(sum(spice_samples) / len(spice_samples), 1) if spice_samples else None
    avg_spend = round(sum(spend_totals) / len(spend_totals)) if spend_totals else None

    fav_ids = list(dict.fromkeys((pref.liked_dish_ids or []) + [d for d, _ in dish_counts.most_common(6)]))
    favourite_dishes: List[Dict[str, Any]] = []
    for did in fav_ids[:8]:
        dish = db.scalar(select(Dish).options(selectinload(Dish.restaurant)).where(Dish.id == did))
        if dish is None:
            continue
        safety = check_dish_for_user(dish, user)
        favourite_dishes.append(
            {
                "dish_id": dish.id,
                "name": dish.name,
                "restaurant_id": dish.restaurant_id,
                "restaurant_name": dish.restaurant.name if dish.restaurant else dish.restaurant_id,
                "cuisine": dish.restaurant.cuisine if dish.restaurant else "",
                "price": dish.price,
                "veg_type": dish.veg_type,
                "spice_level": dish.spice_level,
                "rating": dish.rating,
                "order_count": dish_counts.get(dish.id, 0),
                "explicitly_liked": dish.id in (pref.liked_dish_ids or []),
                "safe_for_user": safety.safe,
            }
        )

    recent_orders_summary = [
        {
            "order_id": o.id,
            "restaurant_id": o.restaurant_id,
            "restaurant_name": o.restaurant.name if o.restaurant else o.restaurant_id,
            "cuisine": o.restaurant.cuisine if o.restaurant else "",
            "total_amount": o.total_amount,
            "status": o.status,
            "item_count": sum(i.quantity for i in o.items),
            "items_preview": ", ".join(f"{i.quantity}× {i.dish_name}" for i in o.items[:3]),
            "created_at": o.created_at.isoformat(),
        }
        for o in orders[:6]
    ]

    return {
        "authoritative_profile": {
            "diet": user.diet,
            "allergens": list(user.allergens or []),
            "city": user.city,
            "default_budget": user.default_budget,
        },
        "memory_enabled": pref.memory_enabled,
        "explicit_preferences": {
            "preferred_cuisines": list(pref.preferred_cuisines or []),
            "preferred_spice": pref.preferred_spice,
            "preferred_meal_times": list(pref.preferred_meal_times or []),
            "liked_dish_ids": list(pref.liked_dish_ids or []),
            "disliked_dish_ids": list(pref.disliked_dish_ids or []),
        },
        "inferred_insights": {
            "orders_analyzed": len(orders) if pref.memory_enabled else 0,
            "average_order_spend": avg_spend,
            "inferred_spice_level": inferred_spice,
            "top_cuisines": inferred_cuisines,
            "has_sufficient_history": len(orders) > 0 and pref.memory_enabled,
        },
        "favourite_dishes": favourite_dishes,
        "recent_orders": recent_orders_summary,
    }


def update_taste_preferences(
    db: Session,
    user: User,
    *,
    memory_enabled: Optional[bool] = None,
    preferred_cuisines: Optional[List[str]] = None,
    preferred_spice: Optional[int] = None,
    preferred_meal_times: Optional[List[str]] = None,
) -> Dict[str, Any]:
    pref = get_or_create_taste_pref(db, user)
    if memory_enabled is not None:
        pref.memory_enabled = bool(memory_enabled)
    if preferred_cuisines is not None:
        pref.preferred_cuisines = [c.strip() for c in preferred_cuisines if c and c.strip()][:8]
    if preferred_spice is not None:
        pref.preferred_spice = max(0, min(5, int(preferred_spice)))
    if preferred_meal_times is not None:
        pref.preferred_meal_times = [m.strip() for m in preferred_meal_times if m and m.strip()][:4]
    pref.updated_at = utcnow()
    db.commit()
    return get_food_dna_profile(db, user)


def set_dish_feedback(db: Session, user: User, *, dish_id: str, sentiment: str) -> Dict[str, Any]:
    did = dish_id.strip().upper()
    if db.get(Dish, did) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Dish '{did}' not found.")
    pref = get_or_create_taste_pref(db, user)
    liked = list(pref.liked_dish_ids or [])
    disliked = list(pref.disliked_dish_ids or [])
    if sentiment == "like":
        if did not in liked:
            liked.append(did)
        disliked = [x for x in disliked if x != did]
    elif sentiment == "dislike":
        if did not in disliked:
            disliked.append(did)
        liked = [x for x in liked if x != did]
    else:
        liked = [x for x in liked if x != did]
        disliked = [x for x in disliked if x != did]
    pref.liked_dish_ids = liked
    pref.disliked_dish_ids = disliked
    pref.updated_at = utcnow()
    db.commit()
    return get_food_dna_profile(db, user)


def clear_learned_preferences(db: Session, user: User) -> Dict[str, Any]:
    pref = get_or_create_taste_pref(db, user)
    pref.preferred_cuisines = []
    pref.preferred_spice = None
    pref.preferred_meal_times = []
    pref.liked_dish_ids = []
    pref.disliked_dish_ids = []
    pref.updated_at = utcnow()
    db.commit()
    return get_food_dna_profile(db, user)


def get_personalized_recommendations(db: Session, user: User, limit: int = 8) -> Dict[str, Any]:
    pref = get_or_create_taste_pref(db, user)
    dna = get_food_dna_profile(db, user)

    fav_cuisines = set(pref.preferred_cuisines or [])
    for c in dna["inferred_insights"]["top_cuisines"][:3]:
        fav_cuisines.add(c["cuisine"])

    target_spice = pref.preferred_spice
    if target_spice is None and dna["inferred_insights"]["inferred_spice_level"] is not None:
        target_spice = round(dna["inferred_insights"]["inferred_spice_level"])

    disliked = set(pref.disliked_dish_ids or [])
    liked = set(pref.liked_dish_ids or [])
    budget = user.default_budget

    city_norm = normalize_city(user.city)
    rests = db.scalars(
        select(Restaurant)
        .options(selectinload(Restaurant.dishes))
        .where(Restaurant.is_open.is_(True), Restaurant.city.ilike(city_norm))
    ).all()

    scored: List[tuple[float, Dict[str, Any]]] = []
    for rest in rests:
        cuisine_boost = 1.5 if rest.cuisine in fav_cuisines else 0.0
        for dish in rest.dishes:
            if dish.id in disliked:
                continue
            if not check_dish_for_user(dish, user).safe:
                continue
            if budget and dish.price > budget:
                continue

            spice_score = 0.0
            if target_spice is not None:
                spice_score = max(0.0, 1.0 - abs(dish.spice_level - target_spice) * 0.35)
            like_boost = 2.0 if dish.id in liked else 0.0
            total_score = dish.rating + cuisine_boost + spice_score + like_boost
            reason = (
                "Explicitly liked"
                if dish.id in liked
                else f"Matches your favourite {rest.cuisine} taste"
                if rest.cuisine in fav_cuisines
                else f"Safe high-rated {user.diet} pick in {city_norm}"
            )
            eta = calculate_eta(rest.lat, rest.lng, user.lat, user.lng, prep_minutes=dish.prep_minutes)
            scored.append(
                (
                    total_score,
                    {
                        "dish_id": dish.id,
                        "name": dish.name,
                        "restaurant_id": rest.id,
                        "restaurant_name": rest.name,
                        "city": rest.city,
                        "cuisine": rest.cuisine,
                        "veg_type": dish.veg_type,
                        "jain_friendly": dish.jain_friendly,
                        "spice_level": dish.spice_level,
                        "allergens": list(dish.allergens or []),
                        "price": dish.price,
                        "rating": dish.rating,
                        "eta_minutes": eta.eta_minutes,
                        "reason": reason,
                    },
                )
            )

    scored.sort(key=lambda x: -x[0])
    return {
        "has_personalized_signals": bool(fav_cuisines or target_spice is not None or liked),
        "diet_enforced": user.diet,
        "allergens_blocked": list(user.allergens or []),
        "recommendations": [item for _, item in scored[: max(1, min(limit, 24))]],
    }


def order_again_to_cart(db: Session, user: User, order_id: str) -> Dict[str, Any]:
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.restaurant), selectinload(Order.items))
        .where(Order.id == order_id.strip())
    )
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    if order.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized order access.")
    rest = order.restaurant
    if rest is None or not rest.is_open:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"'{rest.name if rest else order.restaurant_id}' is currently closed and cannot accept repeat orders.",
        )

    valid_items: List[tuple[Dish, int]] = []
    skipped_reasons: List[str] = []
    for item in order.items:
        dish = db.get(Dish, item.dish_id)
        if dish is None:
            skipped_reasons.append(f"'{item.dish_name}' is no longer available.")
            continue
        safety = check_dish_for_user(dish, user)
        if not safety.safe:
            skipped_reasons.append(" ".join(safety.reasons))
            continue
        valid_items.append((dish, item.quantity))

    if not valid_items:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="None of the dishes from this order pass your current safety/availability rules: " + " ".join(skipped_reasons),
        )

    clear_cart(db, user)
    cart_out = None
    for dish, qty in valid_items:
        cart_out = add_item_to_cart(db, user, dish_id=dish.id, quantity=qty, replace_cart=False)

    return {
        "cart": cart_out.model_dump() if cart_out else {},
        "skipped_notes": skipped_reasons,
        "requires_confirmation": True,
        "message": "Cart updated with current prices and availability. Please review and confirm before ordering.",
    }
