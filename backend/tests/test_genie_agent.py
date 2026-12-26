"""Integration test proving Genie's LangGraph agent executes real /mcp Streamable HTTP tool calls (no DB shortcuts)."""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, List, Optional

import httpx
import pytest
from langchain_core.callbacks import AsyncCallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from genie.agent.graph import run_genie_turn


class _ScriptedToolCallingLLM(BaseChatModel):
    """Minimal deterministic test LLM that drives a real multi-step LangGraph tool loop over MCP."""

    step: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted-test"

    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        return self

    def _generate(self, messages: List[BaseMessage], stop: Optional[List[str]] = None, **kwargs: Any) -> ChatResult:
        raise NotImplementedError("Use async invocation")

    async def _agenerate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[AsyncCallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        tool_msgs = [m for m in messages if isinstance(m, ToolMessage)]
        if len(tool_msgs) == 0:
            msg = AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call_1",
                        "name": "search_restaurants",
                        "args": {"max_price": 300, "min_spice": 3, "limit": 3},
                    }
                ],
                usage_metadata={"input_tokens": 120, "output_tokens": 25, "total_tokens": 145},
            )
            return ChatResult(generations=[ChatGeneration(message=msg)])

        if len(tool_msgs) == 1:
            payload = json.loads(tool_msgs[0].content)
            first_rest = payload["restaurants"][0]
            first_dishes = first_rest.get("dishes") or first_rest.get("matching_dishes")
            first_dish = first_dishes[0]
            msg = AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call_2",
                        "name": "add_to_cart",
                        "args": {"dish_id": first_dish["id"], "quantity": 1},
                    }
                ],
                usage_metadata={"input_tokens": 220, "output_tokens": 20, "total_tokens": 240},
            )
            return ChatResult(generations=[ChatGeneration(message=msg)])

        if len(tool_msgs) == 2:
            msg = AIMessage(
                content="",
                tool_calls=[{"id": "call_3", "name": "preview_order", "args": {}}],
                usage_metadata={"input_tokens": 260, "output_tokens": 12, "total_tokens": 272},
            )
            return ChatResult(generations=[ChatGeneration(message=msg)])

        prev_payload = json.loads(tool_msgs[2].content)
        preview = prev_payload["preview"]
        reply = (
            f"I found a spicy peanut-free vegetarian dish and prepared your preview from "
            f"{preview['restaurant_name']} for ₹{preview['total_amount']} "
            f"(ETA ~{preview['eta_minutes']} mins). Would you like me to place the order?"
        )
        return ChatResult(
            generations=[
                ChatGeneration(
                    message=AIMessage(
                        content=reply,
                        usage_metadata={"input_tokens": 300, "output_tokens": 40, "total_tokens": 340},
                    )
                )
            ]
        )


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.mark.asyncio
async def test_langgraph_genie_executes_real_mcp_pipeline_without_auto_placing():
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        deadline = time.time() + 20
        while time.time() < deadline:
            try:
                if httpx.get(f"{base_url}/health", timeout=1.0).status_code == 200:
                    break
            except Exception:
                time.sleep(0.3)

        tok_data = httpx.post(
            f"{base_url}/api/eval/token",
            json={"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 300},
        ).json()

        res = await run_genie_turn(
            bearer_token=tok_data["token"],
            user_profile={
                "name": "Eval User",
                "city": "Bengaluru",
                "diet": "veg",
                "allergens": ["peanut"],
                "default_budget": 300,
                "delivery_address": "MG Road, Bengaluru",
                "lat": 12.9716,
                "lng": 77.5946,
            },
            history=[],
            user_message="Order something spicy under 300, no peanuts, I am vegetarian.",
            mcp_url=f"{base_url}/mcp/",
            llm_override=_ScriptedToolCallingLLM(),
        )

        called_tools = [tc["tool"] for tc in res["tool_calls"]]
        assert called_tools == ["search_restaurants", "add_to_cart", "preview_order"]
        assert "place_order" not in called_tools
        assert res["artifacts"]["order_preview"]["confirmation_id"].startswith("conf_")
        assert res["artifacts"]["cart"]["item_count"] == 1
        assert res["token_usage"]["total_tokens"] == 997
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
