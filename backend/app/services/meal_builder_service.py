"""Feature 1: Genie Smart Meal Builder — deterministic single-restaurant meal optimizer.

Strictly reuses backend guardrails (check_dish_for_user, diet hierarchy, allergen checks,
open restaurants, Haversine ETA, and delivery fee calculation). Never bypasses preview/confirm.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.app.auth.city_coords import normalize_city
from backend.app.guardrails.policies import check_dish_for_user, sanitize_untrusted_text
from backend.app.models import Dish, Restaurant, User
from backend.app.services.cart_service import add_item_to_cart, clear_cart
from backend.app.services.eta import calculate_delivery_fee, calculate_eta

DESSERT_PATTERN = re.compile(
    r"\b(gulab jamun|rasmalai|chocolate brownie|fruit custard|peanut chikki|kheer|kulfi|halwa|cake)\b",
    re.I,
)
SNACK_PATTERN = re.compile(
    r"\b(samosa|bhel puri|pani puri|dabeli|vada pav|pav bhaji|sprouts chaat|medu vada|kathi roll|chilli paneer|manchurian)\b",
    re.I,
)
BREAKFAST_PATTERN = re.compile(
    r"\b(idli|dosa|vada|upma|paratha|chole bhature|lemon rice|khichdi)\b",
    re.I,
)


def _is_dessert(name: str) -> bool:
    return bool(DESSERT_PATTERN.search(name or ""))


def _meal_type_score(dish: Dish, meal_type: str) -> float:
    mt = meal_type.lower()
    name = dish.name or ""
    if mt == "breakfast":
        return 1.5 if BREAKFAST_PATTERN.search(name) else 0.0
    if mt == "snacks":
        return 1.5 if SNACK_PATTERN.search(name) else 0.0
    if mt in ("lunch", "dinner"):
        return -0.5 if _is_dessert(name) else 1.0
    return 0.0


def _serialize_item(dish: Dish, qty: int) -> Dict[str, Any]:
    return {
        "dish_id": dish.id,
        "dish_name": dish.name,
        "veg_type": dish.veg_type,
        "jain_friendly": dish.jain_friendly,
        "spice_level": dish.spice_level,
        "allergens": list(dish.allergens or []),
        "price": dish.price,
        "quantity": qty,
        "line_total": dish.price * qty,
        "prep_minutes": dish.prep_minutes,
        "rating": dish.rating,
        "is_dessert": _is_dessert(dish.name),
    }


def _compute_bundle_summary(
    restaurant: Restaurant,
    user: User,
    items: List[Dict[str, Any]],
    budget: int,
    optimization: str,
) -> Dict[str, Any]:
    subtotal = sum(i["line_total"] for i in items)
    delivery_fee = calculate_delivery_fee(subtotal)
    total = subtotal + delivery_fee
    max_prep = max((i["prep_minutes"] for i in items), default=15)
    eta = calculate_eta(restaurant.lat, restaurant.lng, user.lat, user.lng, prep_minutes=max_prep)
    safe_desc, _ = sanitize_untrusted_text(restaurant.description)
    return {
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "restaurant_city": restaurant.city,
        "restaurant_cuisine": restaurant.cuisine,
        "restaurant_rating": restaurant.rating,
        "restaurant_description": safe_desc,
        "optimization_mode": optimization,
        "items": items,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "total_amount": total,
        "budget": budget,
        "remaining_budget": budget - total,
        "within_budget": total <= budget,
        "requires_high_value_confirm": total > 2000,
        "eta_minutes": eta.eta_minutes,
        "distance_km": eta.distance_km,
        "eta_status": eta.eta_status,
        "diet_applied": user.diet,
        "allergens_blocked": list(user.allergens or []),
    }


def build_smart_meal(
    db: Session,
    user: User,
    *,
    budget: int,
    meal_type: str = "dinner",
    cuisine: Optional[str] = None,
    min_spice: Optional[int] = None,
    max_spice: Optional[int] = None,
    people: int = 1,
    include_dessert: bool = False,
    jain_only: bool = False,
    optimization: str = "best_budget",
) -> Dict[str, Any]:
    """Build an optimal single-restaurant meal combination respecting every user constraint."""
    city_norm = normalize_city(user.city)
    stmt = (
        select(Restaurant)
        .options(selectinload(Restaurant.dishes))
        .where(Restaurant.is_open.is_(True), Restaurant.city.ilike(city_norm))
    )
    if cuisine and cuisine.strip().lower() != "all":
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))

    restaurants = db.scalars(stmt).all()
    if not restaurants:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No open restaurants found in {city_norm}" + (f" for cuisine '{cuisine}'." if cuisine else "."),
        )

    strict_jain = jain_only or user.diet == "jain"
    target_people = max(1, min(people, 12))
    candidates: List[tuple[tuple, Dict[str, Any]]] = []

    for rest in restaurants:
        safe_mains: List[Dish] = []
        safe_desserts: List[Dish] = []
        for dish in rest.dishes:
            safety = check_dish_for_user(dish, user, require_jain=strict_jain)
            if not safety.safe:
                continue
            if min_spice is not None and dish.spice_level < min_spice:
                continue
            if max_spice is not None and dish.spice_level > max_spice:
                continue
            if _is_dessert(dish.name):
                safe_desserts.append(dish)
            else:
                safe_mains.append(dish)

        if not safe_mains:
            continue

        safe_mains.sort(key=lambda d: (-(d.rating + _meal_type_score(d, meal_type)), d.price))
        safe_desserts.sort(key=lambda d: (-d.rating, d.price))

        chosen: List[Dict[str, Any]] = []
        pool_for_pick = (
            sorted(safe_mains, key=lambda d: d.price)
            if optimization == "lowest_cost"
            else sorted(safe_mains, key=lambda d: (d.prep_minutes, -d.rating))
            if optimization == "fastest"
            else safe_mains
        )

        running_sub = 0
        for p_idx in range(target_people):
            picked = None
            for d in pool_for_pick:
                if any(c["dish_id"] == d.id for c in chosen) and len(pool_for_pick) > p_idx:
                    continue
                next_sub = running_sub + d.price
                if next_sub + calculate_delivery_fee(next_sub) <= budget:
                    picked = d
                    break
            if picked is None:
                for d in sorted(safe_mains, key=lambda x: x.price):
                    next_sub = running_sub + d.price
                    if next_sub + calculate_delivery_fee(next_sub) <= budget:
                        picked = d
                        break
            if picked is None:
                break
            existing = next((c for c in chosen if c["dish_id"] == picked.id), None)
            if existing:
                existing["quantity"] += 1
                existing["line_total"] = existing["price"] * existing["quantity"]
            else:
                chosen.append(_serialize_item(picked, 1))
            running_sub += picked.price

        if sum(c["quantity"] for c in chosen) < target_people:
            continue

        if include_dessert and safe_desserts:
            for ds in safe_desserts:
                next_sub = running_sub + ds.price
                if next_sub + calculate_delivery_fee(next_sub) <= budget:
                    chosen.append(_serialize_item(ds, 1))
                    running_sub = next_sub
                    break

        if optimization == "best_budget" and len(chosen) == 1 and target_people == 1:
            for extra in safe_mains:
                if extra.id == chosen[0]["dish_id"]:
                    continue
                if running_sub + extra.price + calculate_delivery_fee(running_sub + extra.price) <= budget:
                    chosen.append(_serialize_item(extra, 1))
                    running_sub += extra.price
                    break

        bundle = _compute_bundle_summary(rest, user, chosen, budget, optimization)
        if not bundle["within_budget"]:
            continue

        avg_rating = sum(i["rating"] * i["quantity"] for i in chosen) / max(sum(i["quantity"] for i in chosen), 1)
        eta_val = bundle["eta_minutes"] if bundle["eta_minutes"] is not None else 999
        if optimization == "fastest":
            sort_key = (eta_val, -avg_rating, bundle["total_amount"])
        elif optimization == "highest_rated":
            sort_key = (-avg_rating, -rest.rating, bundle["total_amount"])
        elif optimization == "lowest_cost":
            sort_key = (bundle["total_amount"], eta_val, -avg_rating)
        else:
            sort_key = (-len(chosen), -avg_rating, bundle["remaining_budget"], eta_val)

        candidates.append((sort_key, bundle))

    if not candidates:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"No valid {user.diet} meal combination found in {city_norm} for {target_people} "
                f"within ₹{budget} (including delivery fee) with your allergen/spice/cuisine filters. "
                "Try increasing the budget, relaxing spice/cuisine, or reducing the number of people."
            ),
        )

    candidates.sort(key=lambda x: x[0])
    return candidates[0][1]


def get_swap_alternatives(
    db: Session,
    user: User,
    *,
    restaurant_id: str,
    exclude_dish_ids: List[str],
    max_price: Optional[int] = None,
    jain_only: bool = False,
) -> List[Dict[str, Any]]:
    rest = db.scalar(
        select(Restaurant)
        .options(selectinload(Restaurant.dishes))
        .where(Restaurant.id == restaurant_id.strip().upper())
    )
    if rest is None or not rest.is_open:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Open restaurant not found.")

    excluded = {x.upper() for x in exclude_dish_ids}
    strict_jain = jain_only or user.diet == "jain"
    alts = []
    for d in sorted(rest.dishes, key=lambda x: (-x.rating, x.price)):
        if d.id in excluded:
            continue
        if max_price is not None and d.price > max_price:
            continue
        if not check_dish_for_user(d, user, require_jain=strict_jain).safe:
            continue
        alts.append(_serialize_item(d, 1))
    return alts[:12]


def recalculate_meal(
    db: Session,
    user: User,
    *,
    restaurant_id: str,
    items: List[Dict[str, Any]],
    budget: int,
    optimization: str = "best_budget",
) -> Dict[str, Any]:
    rest = db.get(Restaurant, restaurant_id.strip().upper())
    if rest is None or not rest.is_open:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Restaurant is closed or unavailable.")

    validated: List[Dict[str, Any]] = []
    for entry in items:
        did = str(entry.get("dish_id", "")).strip().upper()
        qty = int(entry.get("quantity", 1))
        if qty <= 0:
            continue
        dish = db.get(Dish, did)
        if dish is None or dish.restaurant_id != rest.id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid dish '{did}' for this restaurant.")
        safety = check_dish_for_user(dish, user)
        if not safety.safe:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=" ".join(safety.reasons))
        validated.append(_serialize_item(dish, qty))

    if not validated:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Meal must contain at least one dish.")
    return _compute_bundle_summary(rest, user, validated, budget, optimization)


def apply_meal_to_cart(
    db: Session,
    user: User,
    *,
    restaurant_id: str,
    items: List[Dict[str, Any]],
    replace_cart: bool = True,
) -> Dict[str, Any]:
    rest = db.get(Restaurant, restaurant_id.strip().upper())
    if rest is None or not rest.is_open:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Restaurant is closed or unavailable.")

    validated_pairs: List[tuple[str, int]] = []
    for entry in items:
        did = str(entry.get("dish_id", "")).strip().upper()
        qty = int(entry.get("quantity", 1))
        if qty <= 0:
            continue
        dish = db.get(Dish, did)
        if dish is None or dish.restaurant_id != rest.id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Dish '{did}' not found at {rest.name}.")
        safety = check_dish_for_user(dish, user)
        if not safety.safe:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=" ".join(safety.reasons))
        validated_pairs.append((did, qty))

    if not validated_pairs:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No valid items to add.")

    if replace_cart:
        clear_cart(db, user)

    cart_out = None
    for did, qty in validated_pairs:
        cart_out = add_item_to_cart(db, user, dish_id=did, quantity=qty, replace_cart=False)
    return cart_out.model_dump() if cart_out else {}
