"""Feature 3 API routes: Collaborative AI Group Ordering Room (with live SSE sync)."""
from __future__ import annotations

import asyncio
import json
from typing import AsyncGenerator, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from backend.app.auth.deps import get_current_user, resolve_user_from_token
from backend.app.database import SessionLocal, get_db
from backend.app.models import User
from backend.app.services.group_order_service import (
    add_group_item,
    create_group_room,
    get_group_room,
    join_group_room,
    list_my_rooms,
    place_group_order,
    preview_group_order,
    set_participant_ready,
    suggest_group_meal,
    update_group_item,
)

router = APIRouter(prefix="/api/groups", tags=["Group Ordering"])


class CreateGroupRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    group_budget: int = Field(ge=100, le=50000)
    city: Optional[str] = None
    delivery_address: Optional[str] = None
    host_personal_budget: Optional[int] = Field(default=None, ge=50, le=50000)


class JoinGroupRequest(BaseModel):
    display_name: Optional[str] = Field(default=None, max_length=80)
    diet: Optional[str] = None
    allergens: Optional[List[str]] = None
    budget: Optional[int] = Field(default=None, ge=50, le=50000)


class ReadyRequest(BaseModel):
    is_ready: bool


class GroupItemAddRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=30)


class GroupItemUpdateRequest(BaseModel):
    quantity: int = Field(ge=0, le=30)


class GroupPlaceRequest(BaseModel):
    confirmation_id: str
    confirm_high_value: bool = False


@router.get("")
def my_groups(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return {"rooms": list_my_rooms(db, user)}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_room(
    payload: CreateGroupRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return create_group_room(
        db,
        user,
        name=payload.name,
        group_budget=payload.group_budget,
        city=payload.city,
        delivery_address=payload.delivery_address,
        host_personal_budget=payload.host_personal_budget,
    )


@router.post("/{invite_code}/join")
def join_room(
    invite_code: str,
    payload: JoinGroupRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return join_group_room(
        db,
        user,
        invite_code,
        display_name=payload.display_name,
        diet=payload.diet,
        allergens=payload.allergens,
        budget=payload.budget,
    )


@router.get("/{invite_code}")
def get_room(
    invite_code: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return get_group_room(db, user, invite_code)


@router.patch("/{invite_code}/ready")
def ready(
    invite_code: str,
    payload: ReadyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return set_participant_ready(db, user, invite_code, payload.is_ready)


@router.post("/{invite_code}/items")
def add_item(
    invite_code: str,
    payload: GroupItemAddRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return add_group_item(db, user, invite_code, dish_id=payload.dish_id, quantity=payload.quantity)


@router.patch("/{invite_code}/items/{item_id}")
def update_item(
    invite_code: str,
    item_id: str,
    payload: GroupItemUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return update_group_item(db, user, invite_code, item_id=item_id, quantity=payload.quantity)


@router.post("/{invite_code}/suggest")
def suggest(
    invite_code: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return suggest_group_meal(db, user, invite_code)


@router.post("/{invite_code}/preview")
def preview(
    invite_code: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return preview_group_order(db, user, invite_code)


@router.post("/{invite_code}/place", status_code=status.HTTP_201_CREATED)
def place(
    invite_code: str,
    payload: GroupPlaceRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return place_group_order(
        db,
        user,
        invite_code,
        confirmation_id=payload.confirmation_id,
        confirm_high_value=payload.confirm_high_value,
    )


@router.get("/{invite_code}/stream")
async def stream_room(
    invite_code: str,
    request: Request,
    token: Optional[str] = Query(default=None),
) -> EventSourceResponse:
    """Real-time SSE stream pushing collaborative group room state updates."""
    auth_header = request.headers.get("authorization", "")
    raw_token = token or (auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else "")
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing authentication token.")

    with SessionLocal() as db:
        user = resolve_user_from_token(db, raw_token)
        uid = user.id
        initial = get_group_room(db, user, invite_code)

    async def event_gen() -> AsyncGenerator[dict, None]:
        last_ver = initial["version"]
        yield {"event": "room_update", "data": json.dumps(initial, default=str)}
        for _ in range(300):
            if await request.is_disconnected():
                break
            await asyncio.sleep(1.5)
            with SessionLocal() as db:
                usr = db.get(User, uid)
                if usr is None:
                    break
                try:
                    curr = get_group_room(db, usr, invite_code)
                except HTTPException:
                    break
            if curr["version"] != last_ver:
                last_ver = curr["version"]
                yield {"event": "room_update", "data": json.dumps(curr, default=str)}
                if curr["status"] in ("PLACED", "CLOSED"):
                    break

    return EventSourceResponse(event_gen(), sep="\n")
