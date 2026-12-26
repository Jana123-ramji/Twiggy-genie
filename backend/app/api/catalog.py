from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.auth.deps import get_current_user
from backend.app.database import get_db
from backend.app.models import DishImage, RestaurantImage, User
from backend.app.schemas.commerce import DishCatalogResponse, MenuResponse, RestaurantSearchResponse
from backend.app.services.catalog_service import (
    get_catalog_stats,
    get_restaurant_menu,
    list_catalog_dishes,
    search_restaurants,
)

router = APIRouter(prefix="/api", tags=["Restaurants & Menus"])


@router.get("/restaurants", response_model=RestaurantSearchResponse)
def list_restaurants(
    query: Optional[str] = Query(default=None),
    city: Optional[str] = Query(default=None),
    cuisine: Optional[str] = Query(default=None),
    veg_only: bool = Query(default=False),
    jain_only: bool = Query(default=False),
    max_price: Optional[int] = Query(default=None, gt=0),
    min_rating: Optional[float] = Query(default=None, ge=0, le=5),
    min_spice: Optional[int] = Query(default=None, ge=0, le=5),
    max_spice: Optional[int] = Query(default=None, ge=0, le=5),
    exclude_allergens: Optional[str] = Query(default=None, description="Comma-separated allergens"),
    max_eta_minutes: Optional[int] = Query(default=None, gt=0),
    open_only: bool = Query(default=False),
    include_all: bool = Query(default=False),
    limit: int = Query(default=120, ge=1, le=150),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RestaurantSearchResponse:
    extra = [x.strip() for x in exclude_allergens.split(",")] if exclude_allergens else None
    return search_restaurants(
        db,
        user,
        query=query,
        city=city,
        cuisine=cuisine,
        veg_only=veg_only,
        jain_only=jain_only,
        max_price=max_price,
        min_rating=min_rating,
        min_spice=min_spice,
        max_spice=max_spice,
        exclude_allergens=extra,
        max_eta_minutes=max_eta_minutes,
        open_only=open_only,
        include_all=include_all,
        limit=limit,
    )


@router.get("/restaurants/{restaurant_id}", response_model=MenuResponse)
def restaurant_detail_alias(
    restaurant_id: str,
    include_unsafe: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MenuResponse:
    return get_restaurant_menu(db, user, restaurant_id, include_unsafe=include_unsafe)


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuResponse)
def restaurant_menu(
    restaurant_id: str,
    query: Optional[str] = Query(default=None),
    max_price: Optional[int] = Query(default=None, gt=0),
    jain_only: bool = Query(default=False),
    min_spice: Optional[int] = Query(default=None, ge=0, le=5),
    max_spice: Optional[int] = Query(default=None, ge=0, le=5),
    include_unsafe: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MenuResponse:
    return get_restaurant_menu(
        db,
        user,
        restaurant_id,
        include_unsafe=include_unsafe,
        query=query,
        max_price=max_price,
        jain_only=jain_only,
        min_spice=min_spice,
        max_spice=max_spice,
    )


@router.get("/catalog/stats")
def catalog_stats(db: Session = Depends(get_db)) -> dict:
    return get_catalog_stats(db)


@router.get("/dish-images/manifest")
def dish_image_manifest(db: Session = Depends(get_db)) -> dict:
    """Return persistent dish_id -> unique image_url mapping from the dish_images table."""
    rows = db.query(DishImage.dish_id, DishImage.image_url).all()
    return {
        "entity": "dish",
        "total_mapped": len(rows),
        "images": {did: url for did, url in rows if "/assets/restaurants/" not in url},
    }


@router.get("/restaurant-images/manifest")
def restaurant_image_manifest(db: Session = Depends(get_db)) -> dict:
    """Return persistent restaurant_id -> unique storefront/interior image_url mapping.

    Strictly isolated from dish_images — never returns dish asset paths.
    """
    rows = db.query(RestaurantImage.restaurant_id, RestaurantImage.image_url).all()
    return {
        "entity": "restaurant",
        "total_mapped": len(rows),
        "images": {rid: url for rid, url in rows if "/assets/dishes/" not in url},
    }


@router.get("/dishes", response_model=DishCatalogResponse)
def list_all_dishes(
    query: Optional[str] = Query(default=None),
    city: Optional[str] = Query(default=None),
    cuisine: Optional[str] = Query(default=None),
    veg_type: Optional[str] = Query(default=None),
    jain_only: bool = Query(default=False),
    max_price: Optional[int] = Query(default=None, gt=0),
    min_spice: Optional[int] = Query(default=None, ge=0, le=5),
    open_only: bool = Query(default=False),
    safe_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=48, ge=12, le=120),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DishCatalogResponse:
    return list_catalog_dishes(
        db,
        user,
        query=query,
        city=city,
        cuisine=cuisine,
        veg_type=veg_type,
        jain_only=jain_only,
        max_price=max_price,
        min_spice=min_spice,
        open_only=open_only,
        safe_only=safe_only,
        page=page,
        page_size=page_size,
    )
