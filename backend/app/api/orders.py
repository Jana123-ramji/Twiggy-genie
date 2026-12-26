import asyncio
import json
from typing import AsyncGenerator, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from backend.app.auth.deps import get_current_user, resolve_user_from_token
from backend.app.database import SessionLocal, get_db
from backend.app.models import User
from backend.app.schemas.commerce import (
    CancelOrderRequest,
    OrderOut,
    OrderPreviewOut,
    PlaceOrderRequest,
)
from backend.app.services.order_service import (
    cancel_order,
    get_order,
    list_orders,
    place_order,
    preview_order,
)

router = APIRouter(prefix="/api/orders", tags=["Orders"])


@router.post("/preview", response_model=OrderPreviewOut)
def create_order_preview(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderPreviewOut:
    return preview_order(db, user)


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def submit_order(
    payload: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    return place_order(
        db,
        user,
        confirmation_id=payload.confirmation_id,
        confirm_high_value=payload.confirm_high_value,
    )


@router.get("", response_model=List[OrderOut])
def my_orders(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[OrderOut]:
    return list_orders(db, user)


@router.get("/{order_id}", response_model=OrderOut)
def track(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    return get_order(db, user, order_id)


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel(
    order_id: str,
    payload: Optional[CancelOrderRequest] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    reason = payload.reason if payload and payload.reason else "Cancelled by user"
    return cancel_order(db, user, order_id, reason=reason)


@router.get("/{order_id}/stream")
async def stream_order_status(
    order_id: str,
    request: Request,
    token: Optional[str] = Query(default=None, description="Bearer token for EventSource clients"),
) -> EventSourceResponse:
    """SSE stream pushing live order status updates (G3)."""
    auth_header = request.headers.get("authorization", "")
    raw_token = token
    if not raw_token and auth_header.lower().startswith("bearer "):
        raw_token = auth_header[7:].strip()
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing authentication token.")

    with SessionLocal() as db:
        user = resolve_user_from_token(db, raw_token)
        user_id = user.id
        # Verify access immediately before opening SSE stream
        initial_order = get_order(db, user, order_id)

    async def event_generator() -> AsyncGenerator[dict, None]:
        last_key = (initial_order.status, len(initial_order.events))
        yield {
            "event": "order_update",
            "data": initial_order.model_dump_json(),
        }
        if initial_order.status in ("DELIVERED", "CANCELLED"):
            return

        for _ in range(180):
            if await request.is_disconnected():
                break
            await asyncio.sleep(2.0)
            with SessionLocal() as db:
                usr = db.get(User, user_id)
                if usr is None:
                    break
                current = get_order(db, usr, order_id)
            curr_key = (current.status, len(current.events))
            if curr_key != last_key:
                last_key = curr_key
                yield {
                    "event": "order_update",
                    "data": current.model_dump_json(),
                }
                if current.status in ("DELIVERED", "CANCELLED"):
                    yield {"event": "done", "data": json.dumps({"status": current.status})}
                    break

    return EventSourceResponse(event_generator(), sep="\n")
