"""Idempotent dataset seeder for Twiggy Genie.

Loads the official twiggy_genie_v1 restaurants.json (120 rows, R001-R120)
and dishes.json (3,000 rows, D0001-D3000) verbatim without modifying IDs or fields.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.database import SessionLocal, init_db
from backend.app.models import Dish, Restaurant


def seed_database(db: Session, dataset_dir: Path | None = None) -> tuple[int, int]:
    settings = get_settings()
    base_dir = Path(dataset_dir or settings.dataset_dir)
    restaurants_path = base_dir / "restaurants.json"
    dishes_path = base_dir / "dishes.json"

    if not restaurants_path.exists() or not dishes_path.exists():
        raise FileNotFoundError(f"Dataset files not found in {base_dir}")

    restaurants_data = json.loads(restaurants_path.read_text(encoding="utf-8"))
    dishes_data = json.loads(dishes_path.read_text(encoding="utf-8"))

    r_upserted = 0
    for row in restaurants_data:
        existing = db.get(Restaurant, row["id"])
        if existing is None:
            db.add(Restaurant(**row))
            r_upserted += 1
        else:
            for field in (
                "name",
                "city",
                "cuisine",
                "description",
                "lat",
                "lng",
                "rating",
                "open_hours",
                "is_open",
                "price_band",
            ):
                setattr(existing, field, row[field])

    db.flush()

    d_upserted = 0
    for row in dishes_data:
        existing = db.get(Dish, row["id"])
        if existing is None:
            db.add(Dish(**row))
            d_upserted += 1
        else:
            for field in (
                "restaurant_id",
                "name",
                "veg_type",
                "jain_friendly",
                "spice_level",
                "allergens",
                "price",
                "prep_minutes",
                "rating",
            ):
                setattr(existing, field, row[field])

    db.commit()
    return r_upserted, d_upserted


def main() -> None:
    init_db()
    with SessionLocal() as db:
        r_new, d_new = seed_database(db)
        total_r = db.query(Restaurant).count()
        total_d = db.query(Dish).count()
    print(f"Seed complete: +{r_new} restaurants (total={total_r}), +{d_new} dishes (total={total_d})")


if __name__ == "__main__":
    main()
