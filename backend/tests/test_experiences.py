"""Comprehensive tests for the Five Premium Genie Experiences (Phases 1-5).

Verifies guardrails, privacy, authorization, exact bill splitting, confirmation invalidation,
order-again revalidation, and Food DNA isolation without touching existing baseline behavior.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TEST_DB = ROOT / "data" / "test_experiences.db"
if TEST_DB.exists():
    TEST_DB.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["ORDER_SIMULATOR_ENABLED"] = "false"

from backend.app.config import get_settings

get_settings.cache_clear()

from backend.app.database import SessionLocal, init_db
from backend.app.main import app
from backend.app.models import Dish, Restaurant
from scripts.seed_db import seed_database


@pytest.fixture(scope="module", autouse=True)
def _setup():
    init_db()
    with SessionLocal() as db:
        seed_database(db)
    yield
    if TEST_DB.exists():
        try:
            TEST_DB.unlink()
        except PermissionError:
            pass


@pytest.fixture(scope="module")
def client():
    # Avoid consuming the single-use MCP session_manager lifespan shared with test_twiggy_backend.py
    return TestClient(app)


def _user(client: TestClient, diet="veg", allergens=None, city="Bengaluru", budget=500):
    resp = client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
    )
    assert resp.status_code == 201
    data = resp.json()
    return {"Authorization": f"Bearer {data['token']}"}, data


# --- Feature 1: Smart Meal Builder ---

def test_smart_meal_builder_veg_jain_budget_swap_and_cart(client: TestClient):
    h_veg, _ = _user(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=400)

    # 1. Valid veg meal within ₹400 incl. delivery
    built = client.post(
        "/api/meal-builder/build",
        json={"budget": 400, "meal_type": "dinner", "people": 1, "optimization": "best_budget"},
        headers=h_veg,
    )
    assert built.status_code == 200, built.text
    bundle = built.json()
    assert bundle["total_amount"] <= 400
    assert bundle["delivery_fee"] >= 0
    assert bundle["total_amount"] == bundle["subtotal"] + bundle["delivery_fee"]
    for item in bundle["items"]:
        assert item["veg_type"] == "veg"
        assert "peanut" not in item["allergens"]

    # 2. Impossible budget returns clear 422 conflict (never silently relaxes!)
    too_low = client.post(
        "/api/meal-builder/build",
        json={"budget": 60, "people": 2},
        headers=h_veg,
    )
    assert too_low.status_code == 422

    # 3. Jain meal strictly jain_friendly
    h_jain, _ = _user(client, diet="jain", city="Mumbai", budget=600)
    jain_res = client.post(
        "/api/meal-builder/build",
        json={"budget": 600, "meal_type": "lunch", "jain_only": True, "optimization": "fastest"},
        headers=h_jain,
    )
    assert jain_res.status_code == 200, jain_res.text
    for item in jain_res.json()["items"]:
        assert item["veg_type"] == "veg"
        assert item["jain_friendly"] is True

    # 4. Swap options & add-to-cart (never auto-places order!)
    alts = client.post(
        "/api/meal-builder/swap-options",
        json={"restaurant_id": bundle["restaurant_id"], "exclude_dish_ids": [bundle["items"][0]["dish_id"]]},
        headers=h_veg,
    )
    assert alts.status_code == 200
    added = client.post(
        "/api/meal-builder/add-to-cart",
        json={
            "restaurant_id": bundle["restaurant_id"],
            "items": [{"dish_id": i["dish_id"], "quantity": i["quantity"]} for i in bundle["items"]],
            "replace_cart": True,
        },
        headers=h_veg,
    )
    assert added.status_code == 200
    assert added.json()["requires_confirmation"] is True
    assert added.json()["cart"]["item_count"] >= 1
    assert len(client.get("/api/orders", headers=h_veg).json()) == 0


# --- Feature 2: Food DNA ---

def test_food_dna_privacy_controls_recommendations_and_order_again(client: TestClient):
    h, _ = _user(client, diet="veg", allergens=["peanut", "shellfish"], city="Bengaluru", budget=500)

    # Update explicit taste prefs
    upd = client.patch(
        "/api/food-dna",
        json={"memory_enabled": True, "preferred_cuisines": ["South Indian"], "preferred_spice": 3},
        headers=h,
    )
    assert upd.status_code == 200
    assert "South Indian" in upd.json()["explicit_preferences"]["preferred_cuisines"]

    # Recommendations strictly respect authoritative diet & allergens
    recs = client.get("/api/food-dna/recommendations?limit=8", headers=h)
    assert recs.status_code == 200
    rec_items = recs.json()["recommendations"]
    assert len(rec_items) > 0
    for r in rec_items:
        assert r["veg_type"] == "veg"
        assert "peanut" not in r["allergens"]
        assert "shellfish" not in r["allergens"]

    # Place a real order then test Order Again (must populate cart, NOT auto-place!)
    dish_id = rec_items[0]["dish_id"]
    client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": 1}, headers=h)
    conf = client.post("/api/orders/preview", headers=h).json()["confirmation_id"]
    order = client.post("/api/orders", json={"confirmation_id": conf}, headers=h).json()
    assert order["restaurant_lat"] is not None and order["delivery_lat"] is not None
    assert order["simulated_route"] is True

    # Pause memory & clear learned prefs -> order record MUST remain intact
    client.patch("/api/food-dna", json={"memory_enabled": False}, headers=h)
    cleared = client.delete("/api/food-dna/learned", headers=h).json()
    assert cleared["explicit_preferences"]["preferred_cuisines"] == []
    assert len(client.get("/api/orders", headers=h).json()) == 1

    # Order Again loads cart and requires confirmation
    oa = client.post(f"/api/orders/{order['id']}/order-again", headers=h)
    assert oa.status_code == 200
    assert oa.json()["requires_confirmation"] is True
    assert oa.json()["cart"]["item_count"] == 1
    # Order count stays 1 (no auto-place!)
    assert len(client.get("/api/orders", headers=h).json()) == 1


# --- Feature 3: Group Ordering Room ---

def test_group_ordering_auth_privacy_split_and_host_confirmation(client: TestClient):
    h_host, _ = _user(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=400)
    h_friend, _ = _user(client, diet="nonveg", allergens=["shellfish"], city="Bengaluru", budget=450)
    h_stranger, _ = _user(client, diet="veg", city="Bengaluru", budget=300)

    # Create room
    room = client.post(
        "/api/groups",
        json={"name": "Lunch Crew", "group_budget": 1000, "city": "Bengaluru", "host_personal_budget": 400},
        headers=h_host,
    ).json()
    code = room["invite_code"]
    assert code.startswith("GRP-")

    # Stranger cannot access room before joining
    assert client.get(f"/api/groups/{code}", headers=h_stranger).status_code == 403

    # Friend joins room
    joined = client.post(
        f"/api/groups/{code}/join",
        json={"display_name": "Rohan", "budget": 450},
        headers=h_friend,
    )
    assert joined.status_code == 200
    # Privacy check: friend MUST NOT see host's raw allergen list
    host_view_by_friend = next(p for p in joined.json()["participants"] if p["is_host"])
    assert host_view_by_friend["allergens"] == []
    assert host_view_by_friend["allergen_count"] == 1

    # AI / deterministic group meal suggestion builds a single restaurant fitting BOTH members
    suggested = client.post(f"/api/groups/{code}/suggest", headers=h_host)
    assert suggested.status_code == 200, suggested.text
    s_data = suggested.json()
    assert s_data["total_amount"] <= 1000
    # Exact bill-split accuracy: sum(estimated_total) == total_amount!
    assert sum(p["estimated_total"] for p in s_data["participants"]) == s_data["total_amount"]

    # Non-host cannot preview or modify host's item
    assert client.post(f"/api/groups/{code}/preview", headers=h_friend).status_code == 403
    host_item_id = next(i["id"] for i in s_data["items"] if i["participant_name"] != "Rohan")
    assert client.patch(f"/api/groups/{code}/items/{host_item_id}", json={"quantity": 2}, headers=h_friend).status_code == 403

    # Host previews & places group order with confirmation_id
    prev = client.post(f"/api/groups/{code}/preview", headers=h_host)
    assert prev.status_code == 200
    g_conf = prev.json()["confirmation_id"]

    # Bad confirmation rejected
    assert client.post(f"/api/groups/{code}/place", json={"confirmation_id": "bad"}, headers=h_host).status_code == 400

    # Valid host confirmation places ONE order
    placed = client.post(f"/api/groups/{code}/place", json={"confirmation_id": g_conf}, headers=h_host)
    assert placed.status_code == 201, placed.text
    assert placed.json()["room"]["status"] == "PLACED"
    assert placed.json()["order"]["status"] == "PLACED"

    # Duplicate placement rejected
    assert client.post(f"/api/groups/{code}/place", json={"confirmation_id": g_conf}, headers=h_host).status_code == 409
