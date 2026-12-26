"""Distance-based delivery ETA calculation using the Haversine formula."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from backend.app.config import get_settings


@dataclass
class EtaResult:
    eta_status: str  # "ok" | "coordinates_required"
    distance_km: Optional[float] = None
    travel_minutes: Optional[int] = None
    prep_minutes: Optional[int] = None
    eta_minutes: Optional[int] = None
    message: Optional[str] = None


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two WGS-84 coordinates in kilometers."""
    radius_km = 6371.0088
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return radius_km * c


def calculate_eta(
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: Optional[float],
    user_lng: Optional[float],
    prep_minutes: int = 15,
) -> EtaResult:
    """Calculate realistic delivery ETA: prep_minutes + road-adjusted travel time + pickup buffer."""
    if user_lat is None or user_lng is None:
        return EtaResult(
            eta_status="coordinates_required",
            prep_minutes=prep_minutes,
            message="Delivery coordinates are missing. Please provide your delivery address or location to calculate ETA.",
        )

    settings = get_settings()
    straight_km = haversine_km(restaurant_lat, restaurant_lng, user_lat, user_lng)
    road_km = straight_km * settings.delivery_road_factor
    travel_hours = road_km / max(settings.delivery_avg_speed_kmh, 1.0)
    travel_min = max(3, int(math.ceil(travel_hours * 60.0)) + settings.delivery_pickup_buffer_minutes)
    total_eta = int(prep_minutes) + travel_min

    return EtaResult(
        eta_status="ok",
        distance_km=round(road_km, 2),
        travel_minutes=travel_min,
        prep_minutes=int(prep_minutes),
        eta_minutes=total_eta,
    )


def calculate_delivery_fee(subtotal: int) -> int:
    settings = get_settings()
    if subtotal <= 0:
        return 0
    if subtotal >= settings.delivery_free_above_inr:
        return 0
    return settings.delivery_base_fee_inr
