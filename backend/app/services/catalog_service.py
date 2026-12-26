"""Restaurant search, filtering, and menu retrieval services."""
from __future__ import annotations

from typing import Iterable, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.app.auth.city_coords import normalize_city
from backend.app.guardrails.policies import (
    check_dish_for_user,
    normalize_allergens,
    normalize_diet,
    sanitize_untrusted_text,
)
from backend.app.models import Dish, Restaurant, User
from backend.app.schemas.commerce import (
    CatalogDishOut,
    DishCatalogResponse,
    DishOut,
    MenuResponse,
    RestaurantOut,
    RestaurantSearchResponse,
)
from backend.app.services.eta import calculate_eta


def _serialize_restaurant(
    restaurant: Restaurant,
    user: User,
    *,
    prep_minutes: int = 15,
    matching_dishes: Optional[List[DishOut]] = None,
) -> RestaurantOut:
    eta = calculate_eta(restaurant.lat, restaurant.lng, user.lat, user.lng, prep_minutes=prep_minutes)
    safe_desc, sanitized = sanitize_untrusted_text(restaurant.description)
    return RestaurantOut(
        id=restaurant.id,
        name=restaurant.name,
        city=restaurant.city,
        cuisine=restaurant.cuisine,
        description=safe_desc,
        lat=restaurant.lat,
        lng=restaurant.lng,
        rating=restaurant.rating,
        open_hours=restaurant.open_hours,
        is_open=restaurant.is_open,
        price_band=restaurant.price_band,
        distance_km=eta.distance_km,
        estimated_travel_minutes=eta.travel_minutes,
        eta_minutes=eta.eta_minutes,
        eta_status=eta.eta_status,
        untrusted_content_sanitized=sanitized,
        total_dish_count=len(restaurant.dishes),
        matching_dishes=matching_dishes or [],
    )


def search_restaurants(
    db: Session,
    user: User,
    *,
    query: Optional[str] = None,
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    veg_only: bool = False,
    jain_only: bool = False,
    max_price: Optional[int] = None,
    min_rating: Optional[float] = None,
    min_spice: Optional[int] = None,
    max_spice: Optional[int] = None,
    exclude_allergens: Optional[Iterable[str]] = None,
    max_eta_minutes: Optional[int] = None,
    open_only: bool = True,
    include_all: bool = False,
    limit: int = 15,
) -> RestaurantSearchResponse:
    effective_city = normalize_city(city or user.city)
    stmt = select(Restaurant).options(selectinload(Restaurant.dishes))

    if effective_city and effective_city.lower() != "all":
        stmt = stmt.where(Restaurant.city.ilike(effective_city))
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))

    restaurants = db.scalars(stmt).all()

    effective_diet = normalize_diet(user.diet)
    if jain_only:
        effective_diet = "jain"
    elif veg_only and effective_diet == "nonveg":
        effective_diet = "veg"
    # Note: Never relax a stricter profile diet (e.g. a jain/veg user stays jain/veg).
    strict_jain = jain_only or user.diet == "jain"
    extra_allergens = normalize_allergens(exclude_allergens)
    q_norm = query.strip().lower() if query and query.strip() else None

    results: List[RestaurantOut] = []
    missing_coords_warning = user.lat is None or user.lng is None

    for rest in restaurants:
        rest_name_match = bool(
            q_norm
            and (
                q_norm in rest.name.lower()
                or q_norm in rest.cuisine.lower()
                or q_norm in rest.id.lower()
            )
        )

        # Evaluate candidate dishes strictly through backend guardrails
        candidate_dishes: List[DishOut] = []
        for dish in rest.dishes:
            safety = check_dish_for_user(
                dish,
                user,
                extra_excluded_allergens=extra_allergens,
                require_jain=strict_jain,
            )
            if not safety.safe:
                continue
            if veg_only and dish.veg_type != "veg":
                continue
            if max_price is not None and dish.price > max_price:
                continue
            if min_spice is not None and dish.spice_level < min_spice:
                continue
            if max_spice is not None and dish.spice_level > max_spice:
                continue
            if q_norm and not rest_name_match and q_norm not in dish.name.lower():
                continue

            eta = calculate_eta(rest.lat, rest.lng, user.lat, user.lng, prep_minutes=dish.prep_minutes)
            if max_eta_minutes is not None:
                if eta.eta_status == "ok" and eta.eta_minutes is not None and eta.eta_minutes > max_eta_minutes:
                    continue

            candidate_dishes.append(
                DishOut(
                    id=dish.id,
                    restaurant_id=dish.restaurant_id,
                    name=dish.name,
                    veg_type=dish.veg_type,
                    jain_friendly=dish.jain_friendly,
                    spice_level=dish.spice_level,
                    allergens=list(dish.allergens or []),
                    price=dish.price,
                    prep_minutes=dish.prep_minutes,
                    rating=dish.rating,
                    safe_for_user=True,
                    safety_notes=[],
                    eta_minutes=eta.eta_minutes,
                )
            )

        # Require at least one matching safe dish when filtering by dish criteria
        has_dish_filters = any(
            [
                veg_only,
                jain_only,
                max_price is not None,
                min_spice is not None,
                max_spice is not None,
                max_eta_minutes is not None,
                bool(q_norm and not rest_name_match),
            ]
        )
        if not include_all:
            if has_dish_filters and not candidate_dishes:
                continue
            if not candidate_dishes and not rest_name_match:
                continue
        elif q_norm and not rest_name_match and not candidate_dishes:
            # Also match any dish name in full catalog mode
            if not any(q_norm in d.name.lower() or q_norm in d.id.lower() for d in rest.dishes):
                continue

        candidate_dishes.sort(key=lambda d: (-d.rating, d.price))
        best_prep = min((d.prep_minutes for d in candidate_dishes), default=15)
        results.append(
            _serialize_restaurant(
                rest,
                user,
                prep_minutes=best_prep,
                matching_dishes=candidate_dishes[:5],
            )
        )

    # Sort: open first, fastest ETA (if available), then highest rating
    results.sort(
        key=lambda r: (
            0 if r.is_open else 1,
            r.eta_minutes if r.eta_minutes is not None else 999,
            -r.rating,
        )
    )
    limited = results[: max(1, min(limit, 150))]

    return RestaurantSearchResponse(
        total=len(results),
        city_filter=effective_city or None,
        eta_status="coordinates_required" if missing_coords_warning else "ok",
        eta_message=(
            "Delivery coordinates are missing from your profile; ETA cannot be computed until you provide your address/location."
            if missing_coords_warning
            else None
        ),
        restaurants=limited,
    )


def get_restaurant_menu(
    db: Session,
    user: User,
    restaurant_id: str,
    *,
    include_unsafe: bool = False,
    query: Optional[str] = None,
    max_price: Optional[int] = None,
    jain_only: bool = False,
    min_spice: Optional[int] = None,
    max_spice: Optional[int] = None,
    exclude_allergens: Optional[Iterable[str]] = None,
) -> MenuResponse:
    rid = restaurant_id.strip().upper()
    restaurant = db.scalar(
        select(Restaurant).options(selectinload(Restaurant.dishes)).where(Restaurant.id == rid)
    )
    if restaurant is None:
        # Allow fallback lookup by exact name case-insensitively
        restaurant = db.scalar(
            select(Restaurant)
            .options(selectinload(Restaurant.dishes))
            .where(Restaurant.name.ilike(restaurant_id.strip()))
        )
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant '{restaurant_id}' not found.",
        )

    extra_allergens = normalize_allergens(exclude_allergens)
    q_norm = query.strip().lower() if query and query.strip() else None
    strict_jain = jain_only or user.diet == "jain"

    dishes_out: List[DishOut] = []
    filtered_out = 0
    for dish in sorted(restaurant.dishes, key=lambda d: (-d.rating, d.price)):
        if q_norm and q_norm not in dish.name.lower():
            continue
        if max_price is not None and dish.price > max_price:
            continue
        if min_spice is not None and dish.spice_level < min_spice:
            continue
        if max_spice is not None and dish.spice_level > max_spice:
            continue

        safety = check_dish_for_user(
            dish,
            user,
            extra_excluded_allergens=extra_allergens,
            require_jain=strict_jain,
        )
        if not safety.safe and not include_unsafe:
            filtered_out += 1
            continue

        eta = calculate_eta(
            restaurant.lat,
            restaurant.lng,
            user.lat,
            user.lng,
            prep_minutes=dish.prep_minutes,
        )
        dishes_out.append(
            DishOut(
                id=dish.id,
                restaurant_id=dish.restaurant_id,
                name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                spice_level=dish.spice_level,
                allergens=list(dish.allergens or []),
                price=dish.price,
                prep_minutes=dish.prep_minutes,
                rating=dish.rating,
                safe_for_user=safety.safe,
                safety_notes=safety.reasons,
                eta_minutes=eta.eta_minutes,
            )
        )

    best_prep = min((d.prep_minutes for d in restaurant.dishes), default=15)
    rest_out = _serialize_restaurant(restaurant, user, prep_minutes=best_prep)
    return MenuResponse(
        restaurant=rest_out,
        total_dishes=len(dishes_out),
        filtered_out_count=filtered_out,
        dishes=dishes_out,
    )


def get_catalog_stats(db: Session) -> dict:
    total_restaurants = db.query(Restaurant).count()
    open_restaurants = db.query(Restaurant).filter(Restaurant.is_open.is_(True)).count()
    total_dishes = db.query(Dish).count()
    veg_dishes = db.query(Dish).filter(Dish.veg_type == "veg").count()
    egg_dishes = db.query(Dish).filter(Dish.veg_type == "egg").count()
    nonveg_dishes = db.query(Dish).filter(Dish.veg_type == "nonveg").count()
    jain_dishes = db.query(Dish).filter(Dish.jain_friendly.is_(True)).count()
    return {
        "total_restaurants": total_restaurants,
        "open_restaurants": open_restaurants,
        "closed_restaurants": total_restaurants - open_restaurants,
        "total_dishes": total_dishes,
        "veg_dishes": veg_dishes,
        "egg_dishes": egg_dishes,
        "nonveg_dishes": nonveg_dishes,
        "jain_dishes": jain_dishes,
    }


def list_catalog_dishes(
    db: Session,
    user: User,
    *,
    query: Optional[str] = None,
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    veg_type: Optional[str] = None,
    jain_only: bool = False,
    max_price: Optional[int] = None,
    min_spice: Optional[int] = None,
    open_only: bool = False,
    safe_only: bool = False,
    page: int = 1,
    page_size: int = 48,
) -> DishCatalogResponse:
    """Browse/search across all 3,000 dataset dishes with pagination and server-side safety labels."""
    import math

    stmt = select(Dish).join(Restaurant).options(selectinload(Dish.restaurant))
    if city and city.strip().lower() != "all":
        stmt = stmt.where(Restaurant.city.ilike(normalize_city(city)))
    if cuisine and cuisine.strip().lower() != "all":
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if veg_type and veg_type.strip().lower() != "all":
        stmt = stmt.where(Dish.veg_type == veg_type.strip().lower())
    if jain_only:
        stmt = stmt.where(Dish.jain_friendly.is_(True))
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    if min_spice is not None:
        stmt = stmt.where(Dish.spice_level >= min_spice)
    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))
    if query and query.strip():
        like = f"%{query.strip()}%"
        stmt = stmt.where(
            (Dish.name.ilike(like))
            | (Dish.id.ilike(like))
            | (Restaurant.name.ilike(like))
        )

    stmt = stmt.order_by(Dish.id.asc())
    all_rows = db.scalars(stmt).all()

    filtered: List[CatalogDishOut] = []
    for dish in all_rows:
        rest = dish.restaurant
        safety = check_dish_for_user(dish, user)
        if safe_only and not safety.safe:
            continue
        eta = calculate_eta(rest.lat, rest.lng, user.lat, user.lng, prep_minutes=dish.prep_minutes)
        filtered.append(
            CatalogDishOut(
                id=dish.id,
                restaurant_id=dish.restaurant_id,
                name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                spice_level=dish.spice_level,
                allergens=list(dish.allergens or []),
                price=dish.price,
                prep_minutes=dish.prep_minutes,
                rating=dish.rating,
                safe_for_user=safety.safe,
                safety_notes=safety.reasons,
                eta_minutes=eta.eta_minutes,
                restaurant_name=rest.name,
                restaurant_city=rest.city,
                restaurant_cuisine=rest.cuisine,
                restaurant_is_open=rest.is_open,
                restaurant_rating=rest.rating,
            )
        )

    total = len(filtered)
    safe_page_size = max(12, min(page_size, 120))
    total_pages = max(1, math.ceil(total / safe_page_size))
    safe_page = max(1, min(page, total_pages))
    start = (safe_page - 1) * safe_page_size
    page_items = filtered[start : start + safe_page_size]

    return DishCatalogResponse(
        total=total,
        page=safe_page,
        page_size=safe_page_size,
        total_pages=total_pages,
        safe_only=safe_only,
        dishes=page_items,
    )
