"""Main FastAPI entry point mounting Commerce REST API, Genie SSE Chat, and MCP Server at /mcp."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api import auth, cart, catalog, chat, food_dna, groups, meal_builder, orders
from backend.app.config import get_settings
from backend.app.database import SessionLocal, init_db
from backend.app.models import Restaurant
from backend.app.simulator.order_simulator import run_order_simulator
from mcp_server.server import create_mcp_asgi_app, mcp as mcp_server_instance

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger("twiggy.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    init_db()

    # Auto-seed once if the restaurants table is empty
    with SessionLocal() as db:
        count = db.query(Restaurant).count()
        if count == 0:
            try:
                from scripts.seed_db import seed_database

                r_new, d_new = seed_database(db)
                logger.info("Auto-seeded dataset: %d restaurants, %d dishes.", r_new, d_new)
            except Exception:
                logger.exception("Auto-seed failed; run scripts/seed_db.py manually.")

    stop_event = asyncio.Event()
    sim_task = asyncio.create_task(run_order_simulator(stop_event))

    async with mcp_server_instance.session_manager.run():
        logger.info("Twiggy Genie API + MCP (/mcp) ready in %s mode.", settings.app_env)
        try:
            yield
        finally:
            stop_event.set()
            sim_task.cancel()
            try:
                await sim_task
            except asyncio.CancelledError:
                pass


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Twiggy Genie API",
        description=(
            "AI-Native Food Ordering Platform with Commerce Backend, "
            "authenticated Remote MCP Server (/mcp), and LangGraph Genie Agent."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Mcp-Session-Id"],
    )

    app.include_router(auth.router)
    app.include_router(catalog.router)
    app.include_router(cart.router)
    app.include_router(orders.router)
    app.include_router(chat.router)
    app.include_router(meal_builder.router)
    app.include_router(food_dna.router)
    app.include_router(groups.router)

    @app.get("/health", tags=["System"])
    def health() -> dict:
        return {
            "status": "ok",
            "service": "twiggy-genie",
            "mcp_endpoint": "/mcp",
        }

    # Mount the official Python MCP SDK Streamable HTTP server with Bearer JWT auth
    mcp_asgi_app = create_mcp_asgi_app()
    app.mount("/mcp", mcp_asgi_app)

    return app


app = create_app()
