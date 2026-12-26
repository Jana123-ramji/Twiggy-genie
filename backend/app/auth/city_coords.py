"""Default city center coordinates & canonical city normalization for the 6 Twiggy cities."""
from __future__ import annotations

from typing import Optional, Tuple

CITY_DEFAULTS: dict[str, dict[str, object]] = {
    "Bengaluru": {"lat": 12.9716, "lng": 77.5946, "sample_address": "MG Road, Bengaluru, Karnataka 560001"},
    "Mumbai": {"lat": 19.0760, "lng": 72.8777, "sample_address": "Bandra West, Mumbai, Maharashtra 400050"},
    "Delhi": {"lat": 28.6139, "lng": 77.2090, "sample_address": "Connaught Place, New Delhi, Delhi 110001"},
    "Hyderabad": {"lat": 17.3850, "lng": 78.4867, "sample_address": "Banjara Hills, Hyderabad, Telangana 500034"},
    "Chennai": {"lat": 13.0827, "lng": 80.2707, "sample_address": "T. Nagar, Chennai, Tamil Nadu 600017"},
    "Pune": {"lat": 18.5204, "lng": 73.8567, "sample_address": "Koregaon Park, Pune, Maharashtra 411001"},
}

CITY_ALIASES: dict[str, str] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "delhi": "Delhi",
    "new delhi": "Delhi",
    "ncr": "Delhi",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
    "chennai": "Chennai",
    "madras": "Chennai",
    "pune": "Pune",
    "poona": "Pune",
}


def normalize_city(city: Optional[str]) -> str:
    if not city:
        return ""
    key = " ".join(city.strip().lower().split())
    if key in CITY_ALIASES:
        return CITY_ALIASES[key]
    return city.strip()


def get_city_coords(city: Optional[str]) -> Optional[Tuple[float, float, str]]:
    canonical = normalize_city(city)
    info = CITY_DEFAULTS.get(canonical)
    if not info:
        return None
    return float(info["lat"]), float(info["lng"]), str(info["sample_address"])


SUPPORTED_CITIES = list(CITY_DEFAULTS.keys())
