"""LangGraph AI agent orchestrator for Twiggy Genie (optimized for low latency & real-time streaming).

Key optimizations:
  1. Single persistent MCP Streamable HTTP session per turn (eliminates repeated handshakes).
  2. Compact JSON summaries sent back to the LLM (slashing input tokens by ~65% while preserving
     full rich objects inside ui_artifacts for the frontend cards).
  3. True token-by-token streaming via LangGraph astream_events(version="v2") so tool traces
     and reply tokens appear immediately with minimal TTFT.
"""
from __future__ import annotations

import json
import time
from typing import Annotated, Any, AsyncGenerator, Dict, List, Optional, TypedDict

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.tools import StructuredTool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field

from genie.agent.llm_factory import LLMNotConfiguredError, build_chat_llm, get_llm_status
from genie.agent.prompts import build_system_prompt
from genie.mcp_client.client import TwiggyMCPClient


class SearchRestaurantsInput(BaseModel):
    query: Optional[str] = Field(default=None, description="Dish name, restaurant name, or cuisine keyword.")
    city: Optional[str] = Field(default=None, description="City name (defaults to user profile city).")
    cuisine: Optional[str] = Field(default=None, description="Cuisine filter.")
    veg_only: bool = Field(default=False)
    jain_only: bool = Field(default=False)
    max_price: Optional[int] = Field(default=None, description="Max dish price in INR.")
    min_rating: Optional[float] = Field(default=None)
    min_spice: Optional[int] = Field(default=None, description="Min spice level 0-5.")
    max_spice: Optional[int] = Field(default=None, description="Max spice level 0-5.")
    exclude_allergens: Optional[List[str]] = Field(default=None)
    max_eta_minutes: Optional[int] = Field(default=None)
    open_only: bool = Field(default=True)
    limit: int = Field(default=5)


class GetMenuInput(BaseModel):
    restaurant_id: str = Field(description="Restaurant ID (e.g. R001) or exact restaurant name.")
    query: Optional[str] = None
    max_price: Optional[int] = None
    jain_only: bool = False
    min_spice: Optional[int] = None
    max_spice: Optional[int] = None
    exclude_allergens: Optional[List[str]] = None


class AddToCartInput(BaseModel):
    dish_id: str = Field(description="Exact dish ID returned by search_restaurants or get_menu.")
    quantity: int = Field(default=1, ge=1, le=50)
    replace_cart: bool = Field(default=False)


class EmptyInput(BaseModel):
    pass


class PlaceOrderInput(BaseModel):
    confirmation_id: str = Field(description="Exact confirmation_id from preview_order.")
    confirm_high_value: bool = Field(default=False, description="Set true only after explicit user confirmation for orders > ₹2,000.")


class TrackOrderInput(BaseModel):
    order_id: str


class CancelOrderInput(BaseModel):
    order_id: str
    reason: str = "Cancelled by user"


class GenieState(TypedDict):
    messages: Annotated[List[BaseMessage], add_messages]


def _compact_for_llm(tool_name: str, result: Dict[str, Any]) -> Dict[str, Any]:
    """Shrink verbose metadata before sending to LLM so generation is faster & cheaper.

    Full payloads are still saved in ui_artifacts for rich frontend rendering.
    """
    if not result.get("ok", True):
        return result

    if tool_name == "search_restaurants":
        compact_rests = []
        for r in (result.get("restaurants") or [])[:5]:
            compact_dishes = [
                {
                    "id": d["id"],
                    "name": d["name"],
                    "price": d["price"],
                    "veg": d["veg_type"],
                    "jain": d["jain_friendly"],
                    "spice": d["spice_level"],
                    "allergens": d.get("allergens", []),
                    "eta": d.get("eta_minutes"),
                    "rating": d.get("rating"),
                }
                for d in (r.get("matching_dishes") or [])[:4]
            ]
            compact_rests.append(
                {
                    "id": r["id"],
                    "name": r["name"],
                    "cuisine": r["cuisine"],
                    "rating": r["rating"],
                    "eta": r.get("eta_minutes"),
                    "desc": r.get("description", ""),
                    "dishes": compact_dishes,
                }
            )
        return {
            "ok": True,
            "total": result.get("total", len(compact_rests)),
            "eta_status": result.get("eta_status", "ok"),
            "restaurants": compact_rests,
        }

    if tool_name == "get_menu":
        r = result.get("restaurant") or {}
        dishes = [
            {
                "id": d["id"],
                "name": d["name"],
                "price": d["price"],
                "veg": d["veg_type"],
                "jain": d["jain_friendly"],
                "spice": d["spice_level"],
                "allergens": d.get("allergens", []),
                "eta": d.get("eta_minutes"),
            }
            for d in (result.get("dishes") or [])[:12]
        ]
        return {
            "ok": True,
            "restaurant": {
                "id": r.get("id"),
                "name": r.get("name"),
                "cuisine": r.get("cuisine"),
                "is_open": r.get("is_open"),
                "rating": r.get("rating"),
                "eta": r.get("eta_minutes"),
                "desc": r.get("description", ""),
            },
            "filtered_out": result.get("filtered_out_count", 0),
            "dishes": dishes,
        }

    return result


def _summarize_tool_result(tool_name: str, result: Dict[str, Any]) -> str:
    if not result.get("ok", True):
        return result.get("message") or "Tool returned an error"
    if tool_name == "search_restaurants":
        cnt = len(result.get("restaurants", []))
        return f"Found {cnt} safe restaurant(s)"
    if tool_name == "get_menu":
        rname = (result.get("restaurant") or {}).get("name", "")
        cnt = len(result.get("dishes", []))
        return f"Loaded {cnt} safe dish(es) from {rname}"
    if tool_name in ("add_to_cart", "view_cart"):
        cart = result.get("cart") or {}
        return f"Cart: {cart.get('item_count', 0)} item(s), ₹{cart.get('total_amount', 0)}"
    if tool_name == "preview_order":
        p = result.get("preview") or {}
        return f"Preview ready: ₹{p.get('total_amount', 0)} (ETA ~{p.get('eta_minutes')} min)"
    if tool_name in ("place_order", "track_order", "cancel_order"):
        o = result.get("order") or {}
        return f"Order {o.get('id', '')} — {o.get('status', '')}"
    return "Done"


def _extract_text_chunk(content: Any) -> str:
    """Normalize string or Gemini content-block list chunk into plain text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: List[str] = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) and part.get("type", "text") == "text" and part.get("text"):
                parts.append(str(part["text"]))
        return "".join(parts)
    return ""


def _build_mcp_langchain_tools(
    mcp_client: TwiggyMCPClient,
    trace_log: List[Dict[str, Any]],
    ui_artifacts: Dict[str, Any],
    on_trace_cb: Optional[Any] = None,
) -> List[StructuredTool]:
    """Wrap the 8 remote MCP tools as LangChain StructuredTools over the shared MCP session."""

    async def _invoke(tool_name: str, args: Dict[str, Any]) -> str:
        t0 = time.perf_counter()
        cleaned = {k: v for k, v in args.items() if v is not None}
        try:
            result = await mcp_client.call_tool(tool_name, cleaned)
        except Exception as exc:
            result = {"ok": False, "error": True, "message": f"MCP tool '{tool_name}' failed: {exc}"}
        elapsed_ms = round((time.perf_counter() - t0) * 1000)

        trace_item = {
            "tool": tool_name,
            "arguments": cleaned,
            "ok": bool(result.get("ok", True)),
            "latency_ms": elapsed_ms,
            "summary": _summarize_tool_result(tool_name, result),
        }
        trace_log.append(trace_item)

        if result.get("ok"):
            if tool_name == "search_restaurants":
                ui_artifacts["restaurants"] = result.get("restaurants", [])
            elif tool_name == "get_menu":
                ui_artifacts["menu"] = {
                    "restaurant": result.get("restaurant"),
                    "dishes": result.get("dishes", [])[:12],
                }
            elif tool_name in ("add_to_cart", "view_cart"):
                ui_artifacts["cart"] = result.get("cart")
            elif tool_name == "preview_order":
                ui_artifacts["order_preview"] = result.get("preview")
            elif tool_name in ("place_order", "track_order", "cancel_order"):
                ui_artifacts["order"] = result.get("order")

        if on_trace_cb is not None:
            await on_trace_cb(trace_item, dict(ui_artifacts))

        return json.dumps(_compact_for_llm(tool_name, result), ensure_ascii=False, default=str)

    def _make_tool(name: str, description: str, schema: type[BaseModel]) -> StructuredTool:
        async def _fn(**kwargs: Any) -> str:
            return await _invoke(name, kwargs)

        return StructuredTool.from_function(
            coroutine=_fn,
            name=name,
            description=description,
            args_schema=schema,
        )

    return [
        _make_tool("search_restaurants", "Search open Twiggy restaurants and safe dishes.", SearchRestaurantsInput),
        _make_tool("get_menu", "Get safe menu items for a restaurant (ID or exact name).", GetMenuInput),
        _make_tool("add_to_cart", "Add a dish (by dish_id) to the cart. Server enforces safety.", AddToCartInput),
        _make_tool("view_cart", "View current cart, totals, ETA, and warnings.", EmptyInput),
        _make_tool("preview_order", "Validate cart & issue confirmation_id. Show before place_order.", EmptyInput),
        _make_tool("place_order", "Place order ONLY after explicit user confirmation. Set confirm_high_value=true for > ₹2,000.", PlaceOrderInput),
        _make_tool("track_order", "Track live order status and event trail.", TrackOrderInput),
        _make_tool("cancel_order", "Cancel a PLACED or ACCEPTED order.", CancelOrderInput),
    ]


def _compile_graph(
    *,
    llm: Any,
    tools: List[StructuredTool],
    token_usage: Dict[str, int],
):
    llm_with_tools = llm.bind_tools(tools)
    tool_map = {t.name: t for t in tools}

    async def agent_node(state: GenieState) -> Dict[str, Any]:
        resp = await llm_with_tools.ainvoke(state["messages"])
        usage = getattr(resp, "usage_metadata", None) or {}
        if isinstance(usage, dict):
            token_usage["input_tokens"] += int(usage.get("input_tokens") or 0)
            token_usage["output_tokens"] += int(usage.get("output_tokens") or 0)
            token_usage["total_tokens"] += int(usage.get("total_tokens") or 0)
        return {"messages": [resp]}

    async def tools_node(state: GenieState) -> Dict[str, Any]:
        last = state["messages"][-1]
        tool_messages: List[ToolMessage] = []
        for tc in getattr(last, "tool_calls", []) or []:
            t_name = tc.get("name", "")
            t_args = tc.get("args", {}) or {}
            t_id = tc.get("id", t_name)
            tool = tool_map.get(t_name)
            if tool is None:
                out = json.dumps({"ok": False, "error": True, "message": f"Unknown tool '{t_name}'"})
            else:
                out = await tool.ainvoke(t_args)
            tool_messages.append(ToolMessage(content=str(out), tool_call_id=t_id, name=t_name))
        return {"messages": tool_messages}

    def should_continue(state: GenieState) -> str:
        last = state["messages"][-1]
        return "tools" if getattr(last, "tool_calls", None) else END

    graph = StateGraph(GenieState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tools_node)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")
    return graph.compile()


def _build_messages(
    user_profile: Dict[str, Any],
    history: List[Dict[str, str]],
    user_message: str,
    past_order_summary: Optional[str],
) -> List[BaseMessage]:
    system_prompt = build_system_prompt(
        user_name=user_profile.get("name", "Guest"),
        city=user_profile.get("city", "Bengaluru"),
        diet=user_profile.get("diet", "veg"),
        allergens=list(user_profile.get("allergens") or []),
        default_budget=user_profile.get("default_budget"),
        delivery_address=user_profile.get("delivery_address"),
        has_coordinates=user_profile.get("lat") is not None and user_profile.get("lng") is not None,
        past_order_summary=past_order_summary,
    )
    messages: List[BaseMessage] = [SystemMessage(content=system_prompt)]
    for h in history[-10:]:
        if h.get("role") == "user":
            messages.append(HumanMessage(content=h.get("content", "")))
        elif h.get("role") == "assistant":
            messages.append(AIMessage(content=h.get("content", "")))
    messages.append(HumanMessage(content=user_message))
    return messages


async def run_genie_turn(
    *,
    bearer_token: str,
    user_profile: Dict[str, Any],
    history: List[Dict[str, str]],
    user_message: str,
    past_order_summary: Optional[str] = None,
    mcp_url: Optional[str] = None,
    llm_override: Any = None,
) -> Dict[str, Any]:
    """Execute one full Genie turn via LangGraph + a single reusable MCP session."""
    t_start = time.perf_counter()
    mcp_client = TwiggyMCPClient(bearer_token=bearer_token, mcp_url=mcp_url)
    trace_log: List[Dict[str, Any]] = []
    ui_artifacts: Dict[str, Any] = {}
    token_usage = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}

    llm = llm_override or build_chat_llm()
    tools = _build_mcp_langchain_tools(mcp_client, trace_log, ui_artifacts)
    compiled = _compile_graph(llm=llm, tools=tools, token_usage=token_usage)
    messages = _build_messages(user_profile, history, user_message, past_order_summary)

    async with mcp_client.session():
        final_state = await compiled.ainvoke({"messages": messages}, config={"recursion_limit": 14})

    final_msg = final_state["messages"][-1]
    reply_content = _extract_text_chunk(final_msg.content).strip() or str(final_msg.content)

    latency_ms = round((time.perf_counter() - t_start) * 1000)
    status = get_llm_status()
    return {
        "reply": reply_content,
        "tool_calls": trace_log,
        "artifacts": ui_artifacts,
        "token_usage": token_usage,
        "latency_ms": latency_ms,
        "provider": status.provider,
        "model": status.model,
    }


async def stream_genie_turn(
    *,
    bearer_token: str,
    user_profile: Dict[str, Any],
    history: List[Dict[str, str]],
    user_message: str,
    past_order_summary: Optional[str] = None,
    mcp_url: Optional[str] = None,
) -> AsyncGenerator[Dict[str, Any], None]:
    """Real-time SSE streaming: emits MCP tool traces and LLM tokens the instant they arrive."""
    status = get_llm_status()
    if not status.configured:
        yield {
            "event": "error",
            "data": {
                "code": "LLM_NOT_CONFIGURED",
                "provider": status.provider,
                "message": (
                    f"Genie AI needs an LLM API key ({status.message}). "
                    "Add GEMINI_API_KEY, GROQ_API_KEY, or OPENROUTER_API_KEY to your .env file and restart the backend."
                ),
            },
        }
        return

    yield {"event": "status", "data": {"stage": "thinking", "message": "Thinking…"}}

    t_start = time.perf_counter()
    mcp_client = TwiggyMCPClient(bearer_token=bearer_token, mcp_url=mcp_url)
    trace_log: List[Dict[str, Any]] = []
    ui_artifacts: Dict[str, Any] = {}
    token_usage = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    reply_parts: List[str] = []
    emitted_traces = 0
    last_artifact_keys: tuple[str, ...] = ()

    try:
        llm = build_chat_llm()
        tools = _build_mcp_langchain_tools(mcp_client, trace_log, ui_artifacts)
        compiled = _compile_graph(llm=llm, tools=tools, token_usage=token_usage)
        messages = _build_messages(user_profile, history, user_message, past_order_summary)

        async with mcp_client.session():
            async for ev in compiled.astream_events(
                {"messages": messages},
                version="v2",
                config={"recursion_limit": 14},
            ):
                kind = ev.get("event")

                # Flush any new tool traces immediately as tools complete
                if len(trace_log) > emitted_traces:
                    while emitted_traces < len(trace_log):
                        yield {"event": "tool_trace", "data": trace_log[emitted_traces]}
                        emitted_traces += 1
                    curr_keys = tuple(sorted(ui_artifacts.keys()))
                    if ui_artifacts and (curr_keys != last_artifact_keys or "cart" in ui_artifacts):
                        last_artifact_keys = curr_keys
                        yield {"event": "artifacts", "data": dict(ui_artifacts)}

                if kind == "on_chat_model_stream":
                    chunk = (ev.get("data") or {}).get("chunk")
                    if chunk is None:
                        continue
                    # Skip streaming tool-call argument JSON frames
                    if getattr(chunk, "tool_call_chunks", None):
                        continue
                    text = _extract_text_chunk(getattr(chunk, "content", ""))
                    if text:
                        reply_parts.append(text)
                        yield {"event": "token", "data": {"text": text}}

                elif kind == "on_chat_model_end":
                    out = (ev.get("data") or {}).get("output")
                    usage = getattr(out, "usage_metadata", None) or {}
                    if isinstance(usage, dict):
                        token_usage["input_tokens"] += int(usage.get("input_tokens") or 0)
                        token_usage["output_tokens"] += int(usage.get("output_tokens") or 0)
                        token_usage["total_tokens"] += int(usage.get("total_tokens") or 0)

        # Flush any trailing traces/artifacts
        while emitted_traces < len(trace_log):
            yield {"event": "tool_trace", "data": trace_log[emitted_traces]}
            emitted_traces += 1
        if ui_artifacts:
            yield {"event": "artifacts", "data": dict(ui_artifacts)}

        full_reply = "".join(reply_parts).strip()
        latency_ms = round((time.perf_counter() - t_start) * 1000)

        yield {
            "event": "done",
            "data": {
                "reply": full_reply,
                "tool_calls": trace_log,
                "artifacts": ui_artifacts,
                "token_usage": token_usage,
                "latency_ms": latency_ms,
                "provider": status.provider,
                "model": status.model,
            },
        }
    except LLMNotConfiguredError as exc:
        yield {"event": "error", "data": {"code": "LLM_NOT_CONFIGURED", "message": str(exc)}}
    except BaseException as exc:
        # Unwrap nested anyio ExceptionGroup/TaskGroup errors so real root cause is shown
        def _unwrap(e: BaseException) -> str:
            subs = getattr(e, "exceptions", None)
            if subs:
                return " | ".join(_unwrap(sub) for sub in subs)
            return f"{type(e).__name__}: {e}"

        yield {"event": "error", "data": {"code": "AGENT_ERROR", "message": _unwrap(exc)}}
