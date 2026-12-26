"""Chat & conversation API backed by Genie LangGraph Agent (SSE streaming + preference memory)."""
from __future__ import annotations

import json
from typing import AsyncGenerator, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from sse_starlette.sse import EventSourceResponse

from backend.app.auth.deps import get_current_user
from backend.app.database import SessionLocal, get_db
from backend.app.models import Conversation, Message, Order, User, utcnow
from backend.app.schemas.commerce import (
    ChatRequest,
    ConversationDetailOut,
    ConversationOut,
    MessageOut,
)
from genie.agent.graph import run_genie_turn, stream_genie_turn
from genie.agent.llm_factory import LLMNotConfiguredError, get_llm_status

router = APIRouter(prefix="/api/chat", tags=["Genie AI Chat"])


def _extract_bearer(request: Request) -> str:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


def _build_past_order_summary(db: Session, user_id: str) -> Optional[str]:
    """G2: Summarize recent past orders for 'my usual' preference memory."""
    orders = db.scalars(
        select(Order)
        .options(selectinload(Order.restaurant), selectinload(Order.items))
        .where(Order.user_id == user_id)
        .order_by(Order.created_at.desc())
        .limit(5)
    ).all()
    if not orders:
        return None
    lines = []
    for o in orders:
        items_str = ", ".join(f"{i.quantity}x {i.dish_name} ({i.dish_id})" for i in o.items)
        rname = o.restaurant.name if o.restaurant else o.restaurant_id
        lines.append(f"- {rname} ({o.restaurant_id}): {items_str} — ₹{o.total_amount} [{o.status}]")
    return "\n".join(lines)


def _get_or_create_conversation(db: Session, user: User, conv_id: Optional[str], first_msg: str) -> Conversation:
    if conv_id:
        conv = db.scalar(
            select(Conversation)
            .options(selectinload(Conversation.messages))
            .where(Conversation.id == conv_id, Conversation.user_id == user.id)
        )
        if conv is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
        return conv

    title = first_msg.strip()[:60] + ("…" if len(first_msg.strip()) > 60 else "")
    conv = Conversation(user_id=user.id, title=title or "New conversation", constraints_json={})
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


@router.get("/status")
def llm_status() -> dict:
    st = get_llm_status()
    return {
        "configured": st.configured,
        "provider": st.provider,
        "model": st.model,
        "message": st.message,
    }


@router.get("/conversations", response_model=List[ConversationOut])
def list_conversations(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[ConversationOut]:
    convs = db.scalars(
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc())
        .limit(40)
    ).all()
    return [
        ConversationOut(id=c.id, title=c.title, created_at=c.created_at, updated_at=c.updated_at)
        for c in convs
    ]


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailOut)
def get_conversation(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationDetailOut:
    conv = db.scalar(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.id == conversation_id, Conversation.user_id == user.id)
    )
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    return ConversationDetailOut(
        id=conv.id,
        title=conv.title,
        constraints_json=conv.constraints_json or {},
        messages=[
            MessageOut(
                id=m.id,
                role=m.role,
                content=m.content,
                metadata_json=m.metadata_json or {},
                created_at=m.created_at,
            )
            for m in conv.messages
        ],
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    conv = db.scalar(
        select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user.id)
    )
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    db.delete(conv)
    db.commit()


@router.post("/message")
async def send_message(
    payload: ChatRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Non-streaming chat endpoint (useful for evals and programmatic clients)."""
    bearer_token = _extract_bearer(request)
    conv = _get_or_create_conversation(db, user, payload.conversation_id, payload.message)
    history = [{"role": m.role, "content": m.content} for m in conv.messages]
    past_summary = _build_past_order_summary(db, user.id)

    db.add(Message(conversation_id=conv.id, role="user", content=payload.message, metadata_json={}))
    conv.updated_at = utcnow()
    db.commit()

    user_profile = {
        "name": user.name,
        "city": user.city,
        "diet": user.diet,
        "allergens": user.allergens or [],
        "default_budget": user.default_budget,
        "delivery_address": user.delivery_address,
        "lat": user.lat,
        "lng": user.lng,
    }

    try:
        result = await run_genie_turn(
            bearer_token=bearer_token,
            user_profile=user_profile,
            history=history,
            user_message=payload.message,
            past_order_summary=past_summary,
        )
    except LLMNotConfiguredError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    db.add(
        Message(
            conversation_id=conv.id,
            role="assistant",
            content=result["reply"],
            metadata_json={
                "tool_calls": result["tool_calls"],
                "artifacts": result["artifacts"],
                "token_usage": result["token_usage"],
                "latency_ms": result["latency_ms"],
                "provider": result["provider"],
                "model": result["model"],
            },
        )
    )
    conv.updated_at = utcnow()
    db.commit()

    return {"conversation_id": conv.id, **result}


@router.post("/stream")
async def stream_message(
    payload: ChatRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EventSourceResponse:
    """SSE streaming chat endpoint emitting live status, MCP tool traces, UI artifacts, and tokens."""
    bearer_token = _extract_bearer(request)
    conv = _get_or_create_conversation(db, user, payload.conversation_id, payload.message)
    conv_id = conv.id
    history = [{"role": m.role, "content": m.content} for m in conv.messages]
    past_summary = _build_past_order_summary(db, user.id)

    db.add(Message(conversation_id=conv_id, role="user", content=payload.message, metadata_json={}))
    conv.updated_at = utcnow()
    db.commit()

    user_profile = {
        "name": user.name,
        "city": user.city,
        "diet": user.diet,
        "allergens": user.allergens or [],
        "default_budget": user.default_budget,
        "delivery_address": user.delivery_address,
        "lat": user.lat,
        "lng": user.lng,
    }

    async def event_gen() -> AsyncGenerator[dict, None]:
        yield {"event": "conversation", "data": json.dumps({"conversation_id": conv_id})}
        async for evt in stream_genie_turn(
            bearer_token=bearer_token,
            user_profile=user_profile,
            history=history,
            user_message=payload.message,
            past_order_summary=past_summary,
        ):
            if evt["event"] == "done":
                data = evt["data"]
                with SessionLocal() as inner_db:
                    inner_db.add(
                        Message(
                            conversation_id=conv_id,
                            role="assistant",
                            content=data["reply"],
                            metadata_json={
                                "tool_calls": data["tool_calls"],
                                "artifacts": data["artifacts"],
                                "token_usage": data["token_usage"],
                                "latency_ms": data["latency_ms"],
                                "provider": data["provider"],
                                "model": data["model"],
                            },
                        )
                    )
                    c = inner_db.get(Conversation, conv_id)
                    if c:
                        c.updated_at = utcnow()
                    inner_db.commit()
            yield {"event": evt["event"], "data": json.dumps(evt["data"], ensure_ascii=False, default=str)}

    return EventSourceResponse(event_gen(), sep="\n")
