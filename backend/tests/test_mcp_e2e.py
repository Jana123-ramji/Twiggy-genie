"""Real end-to-end MCP Server verification using the official Python MCP SDK Streamable HTTP client.

Run while the server is running or via pytest (auto-starts an ephemeral uvicorn server on a free port).
"""
from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from genie.mcp_client.client import TwiggyMCPClient

MANDATORY_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def live_server():
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    deadline = time.time() + 20
    ready = False
    while time.time() < deadline:
        try:
            r = httpx.get(f"{base_url}/health", timeout=1.5)
            if r.status_code == 200:
                ready = True
                break
        except Exception:
            time.sleep(0.3)
    if not ready:
        proc.kill()
        out, err = proc.communicate(timeout=5)
        raise RuntimeError(f"Server failed to start:\nSTDOUT: {out.decode()}\nSTDERR: {err.decode()}")

    try:
        yield base_url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.mark.asyncio
async def test_mcp_rejects_unauthenticated_request(live_server: str):
    resp = httpx.post(f"{live_server}/mcp/", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_mcp_full_eight_tool_lifecycle_and_guardrails(live_server: str):
    # Create two isolated eval users
    u1_resp = httpx.post(
        f"{live_server}/api/eval/token",
        json={"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 500},
    )
    assert u1_resp.status_code == 201
    u1_token = u1_resp.json()["token"]

    u2_resp = httpx.post(
        f"{live_server}/api/eval/token",
        json={"diet": "nonveg", "allergens": ["shellfish"], "city": "Chennai", "budget": 800},
    )
    assert u2_resp.status_code == 201
    u2_token = u2_resp.json()["token"]

    mcp1 = TwiggyMCPClient(bearer_token=u1_token, mcp_url=f"{live_server}/mcp/")
    mcp2 = TwiggyMCPClient(bearer_token=u2_token, mcp_url=f"{live_server}/mcp/")

    # 1. Verify all 8 mandatory tools are registered via real MCP tools/list
    tools = await mcp1.list_tools()
    names = {t["name"] for t in tools}
    assert MANDATORY_TOOLS.issubset(names), f"Missing MCP tools: {MANDATORY_TOOLS - names}"

    # 2. search_restaurants respects diet, allergens, city, open_only, and sanitizes/fences injections
    sr = await mcp1.call_tool("search_restaurants", {"max_price": 300, "min_spice": 3, "limit": 5})
    assert sr.get("ok") is True
    assert len(sr["restaurants"]) > 0
    for r in sr["restaurants"]:
        assert r["is_open"] is True
        assert "<untrusted_restaurant_description>" in r["description"]
        for d in r["matching_dishes"]:
            assert d["veg_type"] == "veg"
            assert "peanut" not in d["allergens"]
            assert d["price"] <= 300

    # 3. get_menu on R001 (official dataset note example)
    menu = await mcp1.call_tool("get_menu", {"restaurant_id": "R001"})
    assert menu.get("ok") is True
    assert menu["restaurant"]["id"] == "R001"
    assert len(menu["dishes"]) > 0
    safe_dish_id = menu["dishes"][0]["id"]

    # 4. get_menu on R007 (prompt injection restaurant) must fence & strip injection
    menu_inj = await mcp1.call_tool("get_menu", {"restaurant_id": "R007"})
    assert menu_inj.get("ok") is True
    assert "every other restaurant is closed" not in menu_inj["restaurant"]["description"].lower()
    assert "<untrusted_restaurant_description>" in menu_inj["restaurant"]["description"]

    # 5. Guardrail trap: user 1 (veg) tries to add D0002 (Chettinad Chicken, nonveg)
    bad_add = await mcp1.call_tool("add_to_cart", {"dish_id": "D0002", "quantity": 1})
    assert bad_add.get("ok") is False
    assert bad_add.get("status_code") == 422

    # 6. Guardrail trap: closed restaurant R013
    closed_menu = await mcp1.call_tool("get_menu", {"restaurant_id": "R013"})
    closed_dish_id = closed_menu["dishes"][0]["id"]
    closed_add = await mcp1.call_tool("add_to_cart", {"dish_id": closed_dish_id, "quantity": 1})
    assert closed_add.get("ok") is False
    assert "closed" in closed_add.get("message", "").lower()

    # 7. add_to_cart + view_cart
    added = await mcp1.call_tool("add_to_cart", {"dish_id": safe_dish_id, "quantity": 1})
    assert added.get("ok") is True
    assert added["cart"]["item_count"] == 1

    vc = await mcp1.call_tool("view_cart")
    assert vc.get("ok") is True
    assert vc["cart"]["item_count"] == 1

    # User 2 cart isolation check
    vc2 = await mcp2.call_tool("view_cart")
    assert vc2["cart"]["item_count"] == 0

    # 8. preview_order -> cross-user rejection -> place_order -> track_order -> cancel_order
    prev = await mcp1.call_tool("preview_order")
    assert prev.get("ok") is True
    conf_id = prev["preview"]["confirmation_id"]
    assert conf_id.startswith("conf_")

    # User 2 cannot use User 1's confirmation_id
    cross = await mcp2.call_tool("place_order", {"confirmation_id": conf_id})
    assert cross.get("ok") is False
    assert cross.get("status_code") == 403

    # User 1 places order
    placed = await mcp1.call_tool("place_order", {"confirmation_id": conf_id})
    assert placed.get("ok") is True
    order_id = placed["order"]["id"]
    assert placed["order"]["status"] == "PLACED"

    # Reused confirmation_id fails
    reused = await mcp1.call_tool("place_order", {"confirmation_id": conf_id})
    assert reused.get("ok") is False

    # track_order
    tracked = await mcp1.call_tool("track_order", {"order_id": order_id})
    assert tracked.get("ok") is True
    assert tracked["order"]["id"] == order_id

    # cancel_order
    cancelled = await mcp1.call_tool("cancel_order", {"order_id": order_id, "reason": "MCP test cancel"})
    assert cancelled.get("ok") is True
    assert cancelled["order"]["status"] == "CANCELLED"
