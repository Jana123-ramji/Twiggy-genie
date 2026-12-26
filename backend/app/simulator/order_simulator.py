"""Background order-status simulator driving PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.database import SessionLocal
from backend.app.models import Order
from backend.app.services.order_service import ORDER_LIFECYCLE, advance_order_status

logger = logging.getLogger("twiggy.simulator")

_ACTIVE_STATUSES = tuple(ORDER_LIFECYCLE[:-1])


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def tick_orders(db: Session, step_seconds: int) -> int:
    """Advance any active order whose last status update is older than step_seconds."""
    now = datetime.now(timezone.utc)
    active = db.scalars(select(Order).where(Order.status.in_(_ACTIVE_STATUSES))).all()
    advanced = 0
    for order in active:
        elapsed = (now - _ensure_utc(order.updated_at)).total_seconds()
        if elapsed >= step_seconds:
            if advance_order_status(db, order):
                advanced += 1
    if advanced:
        db.commit()
        logger.info("Order simulator advanced %d order(s).", advanced)
    return advanced


async def run_order_simulator(stop_event: asyncio.Event) -> None:
    settings = get_settings()
    if not settings.order_simulator_enabled:
        logger.info("Order status simulator disabled.")
        return

    step = max(3, settings.order_simulator_step_seconds)
    poll_interval = min(3.0, step / 2.0)
    logger.info("Order status simulator started (step=%ds).", step)

    while not stop_event.is_set():
        try:
            with SessionLocal() as db:
                tick_orders(db, step_seconds=step)
        except Exception:
            logger.exception("Error during order simulator tick")
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=poll_interval)
        except asyncio.TimeoutError:
            pass

    logger.info("Order status simulator stopped.")
