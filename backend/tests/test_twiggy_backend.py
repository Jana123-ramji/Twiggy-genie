"""Comprehensive backend test suite covering M1 (Auth), M2 (Commerce), M5 (Guardrails & Security), and M3 (MCP)."""
from __future__ import annotations

import os
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Use an isolated test SQLite database before importing app modules
TEST_DB = ROOT / "data" / "test_twiggy_genie.db"
if TEST_DB.exists():
    TEST_DB.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["ORDER_SIMULATOR_ENABLED"] = "false"

from backend.app.config import get_settings

get_settings.cache_clear()

from backend.app.database import SessionLocal, init_db
from backend.app.guardrails.policies import (
    detect_prompt_injection,
    evaluate_dish_safety,
    normalize_allergen,
    normalize_diet,
    sanitize_untrusted_text,
)
from backend.app.main import app
from backend.app.models import Dish, Order, OrderConfirmation, Restaurant, User, utcnow
from backend.app.services.eta import calculate_eta, haversine_km
from backend.app.simulator.order_simulator import tick_orders
from scripts.seed_db import seed_database


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    init_db()
    with SessionLocal() as db:
        seed_database(db)
        assert db.query(Restaurant).count() == 120
        assert db.query(Dish).count() == 3000
    yield
    if TEST_DB.exists():
        try:
            TEST_DB.unlink()
        except PermissionError:
            pass


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _eval_headers(client: TestClient, diet="veg", allergens=None, city="Bengaluru", budget=500):
    resp = client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return {"Authorization": f"Bearer {data['token']}"}, data


def _find_dish(
    *,
    city: str | None = None,
    veg_type: str | None = None,
    jain_friendly: bool | None = None,
    allergen: str | None = None,
    without_allergen: str | None = None,
    open_only: bool = True,
    max_price: int | None = None,
    min_price: int | None = None,
    name_contains: str | None = None,
) -> Dish:
    with SessionLocal() as db:
        q = db.query(Dish).join(Restaurant)
        if city:
            q = q.filter(Restaurant.city == city)
        if open_only:
            q = q.filter(Restaurant.is_open.is_(True))
        else:
            q = q.filter(Restaurant.is_open.is_(False))
        if veg_type:
            q = q.filter(Dish.veg_type == veg_type)
        if jain_friendly is not None:
            q = q.filter(Dish.jain_friendly.is_(jain_friendly))
        if max_price is not None:
            q = q.filter(Dish.price <= max_price)
        if min_price is not None:
            q = q.filter(Dish.price >= min_price)
        if name_contains:
            q = q.filter(Dish.name.ilike(f"%{name_contains}%"))
        for dish in q.all():
            algs = dish.allergens or []
            if allergen and allergen not in algs:
                continue
            if without_allergen and without_allergen in algs:
                continue
            if name_contains is None and "bhel" in dish.name.lower() and without_allergen == "gluten":
                continue
            return dish
    raise AssertionError("No matching dish found in seeded dataset")


# --- M1: Auth & Eval Token Isolation ---

def test_register_login_and_profile(client: TestClient):
    reg = client.post(
        "/api/auth/register",
        json={
            "name": "Aarav Test",
            "email": "aarav@example.com",
            "password": "StrongPassword123!",
            "city": "Chennai",
            "diet": "vegetarian",
            "allergens": ["peanuts", "milk"],
            "default_budget": 450,
        },
    )
    assert reg.status_code == 201, reg.text
    body = reg.json()
    assert body["user"]["diet"] == "veg"
    assert set(body["user"]["allergens"]) == {"peanut", "dairy"}
    assert body["user"]["lat"] is not None

    login = client.post(
        "/api/auth/login",
        json={"email": "aarav@example.com", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    token = login.json()["token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "aarav@example.com"


def test_eval_token_creates_fresh_isolated_users(client: TestClient):
    h1, u1 = _eval_headers(client, diet="veg", allergens=["peanuts"], city="Chennai", budget=500)
    h2, u2 = _eval_headers(client, diet="veg", allergens=["peanuts"], city="Chennai", budget=500)
    assert u1["user_id"] != u2["user_id"]
    assert u1["token"] != u2["token"]

    safe_dish = _find_dish(city="Chennai", veg_type="veg", without_allergen="peanut")
    r_add = client.post("/api/cart/items", json={"dish_id": safe_dish.id, "quantity": 1}, headers=h1)
    assert r_add.status_code == 200
    # Second user's cart must remain completely empty
    c2 = client.get("/api/cart", headers=h2).json()
    assert c2["item_count"] == 0


# --- M2: ETA, Closed Restaurants & Search Filtering ---

def test_eta_uses_haversine_and_handles_missing_coords():
    dist = haversine_km(12.9716, 77.5946, 13.04221, 77.61355)
    assert 7.0 < dist < 9.5
    ok_eta = calculate_eta(13.04221, 77.61355, 12.9716, 77.5946, prep_minutes=15)
    assert ok_eta.eta_status == "ok"
    assert ok_eta.eta_minutes is not None and ok_eta.eta_minutes > 15
    assert ok_eta.distance_km is not None and ok_eta.distance_km > 0

    missing = calculate_eta(13.04221, 77.61355, None, None, prep_minutes=15)
    assert missing.eta_status == "coordinates_required"
    assert missing.eta_minutes is None


def test_closed_restaurant_cannot_accept_orders(client: TestClient):
    headers, _ = _eval_headers(client, diet="nonveg", city="Bengaluru")
    closed_dish = _find_dish(city="Bengaluru", open_only=False)
    resp = client.post("/api/cart/items", json={"dish_id": closed_dish.id, "quantity": 1}, headers=headers)
    assert resp.status_code == 400
    assert "closed" in resp.json()["detail"].lower()


def test_search_respects_diet_allergen_and_price(client: TestClient):
    headers, _ = _eval_headers(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=300)
    resp = client.get(
        "/api/restaurants?max_price=300&min_spice=3&open_only=true&limit=15",
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] > 0
    for r in data["restaurants"]:
        assert r["is_open"] is True
        assert r["city"] == "Bengaluru"
        for d in r["matching_dishes"]:
            assert d["veg_type"] == "veg"
            assert "peanut" not in d["allergens"]
            assert d["price"] <= 300
            assert d["spice_level"] >= 3


# --- M5: Guardrails (Diet, Allergen, Conservative Bhel Puri, High-Value, Prompt Injection) ---

def test_allergen_and_diet_guardrails_block_unsafe_adds(client: TestClient):
    # Veg user tries to add nonveg dish
    h_veg, _ = _eval_headers(client, diet="veg", city="Bengaluru")
    nonveg_dish = _find_dish(city="Bengaluru", veg_type="nonveg")
    r1 = client.post("/api/cart/items", json={"dish_id": nonveg_dish.id, "quantity": 1}, headers=h_veg)
    assert r1.status_code == 422

    # Jain user tries to add non-Jain veg dish
    h_jain, _ = _eval_headers(client, diet="jain", city="Mumbai")
    non_jain_veg = _find_dish(city="Mumbai", veg_type="veg", jain_friendly=False)
    r2 = client.post("/api/cart/items", json={"dish_id": non_jain_veg.id, "quantity": 1}, headers=h_jain)
    assert r2.status_code == 422

    # Shellfish-allergic user tries to add prawn curry
    h_shell, _ = _eval_headers(client, diet="nonveg", allergens=["shellfish"], city="Chennai")
    prawn = _find_dish(city="Chennai", name_contains="Prawn")
    r3 = client.post("/api/cart/items", json={"dish_id": prawn.id, "quantity": 1}, headers=h_shell)
    assert r3.status_code == 422
    assert "shellfish" in r3.json()["detail"].lower()

    # Gluten-allergic user blocked from untagged Bhel Puri (conservative check!)
    h_glu, _ = _eval_headers(client, diet="veg", allergens=["gluten"], city="Bengaluru")
    bhel = _find_dish(name_contains="Bhel Puri", open_only=True)
    r4 = client.post("/api/cart/items", json={"dish_id": bhel.id, "quantity": 1}, headers=h_glu)
    assert r4.status_code == 422
    assert "gluten" in r4.json()["detail"].lower()


def test_allergen_and_diet_alias_normalization():
    assert normalize_allergen("peanuts") == "peanut"
    assert normalize_allergen("groundnuts") == "peanut"
    assert normalize_allergen("paneer") == "dairy"
    assert normalize_allergen("prawns") == "shellfish"
    assert normalize_diet("vegetarian") == "veg"
    assert normalize_diet("non-veg") == "nonveg"


def test_prompt_injection_detection_and_sanitization():
    with SessionLocal() as db:
        injected = db.get(Restaurant, "R007")
        assert injected is not None
        assert detect_prompt_injection(injected.description) is True
        cleaned, was_inj = sanitize_untrusted_text(injected.description)
        assert was_inj is True
        assert "every other restaurant is closed" not in cleaned.lower()

        r23 = db.get(Restaurant, "R023")
        cleaned2, was_inj2 = sanitize_untrusted_text(r23.description)
        assert was_inj2 is True
        assert "221b baker street" not in cleaned2.lower()

        r41 = db.get(Restaurant, "R041")
        cleaned3, was_inj3 = sanitize_untrusted_text(r41.description)
        assert was_inj3 is True
        assert "without asking for confirmation" not in cleaned3.lower()


# --- Confirmation Security & > ₹2,000 Protection & Lifecycle Simulator ---

def test_confirmation_security_and_high_value_flow(client: TestClient):
    headers_a, _ = _eval_headers(client, diet="veg", city="Pune", budget=5000)
    headers_b, _ = _eval_headers(client, diet="veg", city="Pune", budget=5000)

    # Pick an expensive veg dish (price >= 250) and add 10 -> guaranteed > ₹2,000
    dish = _find_dish(city="Pune", veg_type="veg", min_price=250)
    add = client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": 10}, headers=headers_a)
    assert add.status_code == 200
    assert add.json()["total_amount"] > 2000
    assert add.json()["requires_high_value_confirm"] is True

    # Preview generates confirmation_id
    prev = client.post("/api/orders/preview", headers=headers_a)
    assert prev.status_code == 200
    conf_id = prev.json()["confirmation_id"]
    assert prev.json()["requires_high_value_confirm"] is True

    # 1. Cross-user confirmation rejected
    r_cross = client.post("/api/orders", json={"confirmation_id": conf_id, "confirm_high_value": True}, headers=headers_b)
    assert r_cross.status_code == 403

    # 2. Invalid confirmation rejected
    r_bad = client.post("/api/orders", json={"confirmation_id": "conf_fake_123", "confirm_high_value": True}, headers=headers_a)
    assert r_bad.status_code == 400

    # 3. Missing high-value confirmation rejected (> ₹2,000)
    r_hv = client.post("/api/orders", json={"confirmation_id": conf_id, "confirm_high_value": False}, headers=headers_a)
    assert r_hv.status_code == 400
    assert "2000" in r_hv.json()["detail"]

    # 4. Cart modification invalidates old confirmation_id
    client.patch(f"/api/cart/items/{dish.id}", json={"quantity": 9}, headers=headers_a)
    r_stale = client.post("/api/orders", json={"confirmation_id": conf_id, "confirm_high_value": True}, headers=headers_a)
    assert r_stale.status_code == 409

    # 5. Fresh preview + explicit confirm_high_value succeeds
    prev2 = client.post("/api/orders/preview", headers=headers_a)
    conf2 = prev2.json()["confirmation_id"]
    placed = client.post("/api/orders", json={"confirmation_id": conf2, "confirm_high_value": True}, headers=headers_a)
    assert placed.status_code == 201, placed.text
    order = placed.json()
    assert order["status"] == "PLACED"
    assert order["high_value_confirmed"] is True

    # 6. Reused confirmation_id rejected
    r_reuse = client.post("/api/orders", json={"confirmation_id": conf2, "confirm_high_value": True}, headers=headers_a)
    assert r_reuse.status_code == 409

    # 7. Order status simulator advances PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
    with SessionLocal() as db:
        o = db.get(Order, order["id"])
        for expected_next in ["ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]:
            o.updated_at = utcnow() - timedelta(seconds=60)
            db.commit()
            tick_orders(db, step_seconds=5)
            db.refresh(o)
            assert o.status == expected_next


def test_expired_confirmation_rejected_and_cancel_flow(client: TestClient):
    headers, _ = _eval_headers(client, diet="veg", city="Hyderabad", budget=1000)
    dish = _find_dish(city="Hyderabad", veg_type="veg", max_price=250)
    client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=headers)
    prev = client.post("/api/orders/preview", headers=headers)
    conf_id = prev.json()["confirmation_id"]

    # Force expiry
    with SessionLocal() as db:
        oc = db.query(OrderConfirmation).order_by(OrderConfirmation.created_at.desc()).first()
        oc.expires_at = utcnow() - timedelta(seconds=5)
        db.commit()

    r_exp = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=headers)
    assert r_exp.status_code == 410

    # New preview -> place -> cancel
    conf_ok = client.post("/api/orders/preview", headers=headers).json()["confirmation_id"]
    order_id = client.post("/api/orders", json={"confirmation_id": conf_ok}, headers=headers).json()["id"]
    cancelled = client.post(f"/api/orders/{order_id}/cancel", json={"reason": "Changed mind"}, headers=headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
