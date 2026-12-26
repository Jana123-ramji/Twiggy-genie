# Twiggy Genie — AI-Native Food Ordering Platform Powered by MCP

**Twiggy Genie** is an end-to-end, AI-native food ordering platform operating across six Indian cities (**Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune**) with 120 real restaurants and 3,000 real dishes from the supplied `twiggy_genie_v1` dataset.

It combines:
1. **Twiggy Commerce Backend** (FastAPI + SQLAlchemy 2.0 + Alembic + PostgreSQL/SQLite + SSE order tracking simulator)
2. **Authenticated Remote MCP Server** (`/mcp` via the official Python MCP SDK **Streamable HTTP** transport, exposing all 8 mandatory tools)
3. **Genie AI Agent** (LangGraph + configurable LLM provider for **Gemini, Groq, OpenRouter, or OpenAI**, connected strictly through a real MCP client — zero DB shortcuts)
4. **Premium React Web App** (React + Vite + TypeScript + Tailwind CSS + Framer Motion + Lucide icons)

---

## System Architecture

```mermaid
flowchart TB
    subgraph Clients["Clients"]
        WEB["Twiggy Genie Web App (React + Vite + TS)"]
        VOICE["Voice Order (Web Speech EN / Hinglish / Tanglish)"]
        EXT["External MCP Clients (Claude / ChatGPT / Gemini / Inspector)"]
    end

    subgraph Experiences["Genie Experiences (Additive UI)"]
        SMB["Smart Meal Builder"]
        GRP["Group Ordering Room (SSE)"]
        DNA["Food DNA & Order Again"]
        TRK["Live Delivery Tracking Map (SSE)"]
    end

    subgraph Backend["FastAPI Backend & ASGI Runtime"]
        API["REST & SSE API (/api/*)"]
        CHAT["Genie Chat Stream (/api/chat/stream)"]
        AGENT["Genie AI Agent (LangGraph + Groq / Gemini / OpenRouter)"]
        AUTH["Bearer JWT Auth Middleware"]
        MCP["Official MCP Server (/mcp — Streamable HTTP)"]
        SVC["Shared Services (Catalog, ETA, Cart, Orders, Meal Builder, Food DNA, Groups)"]
        GUARD["Server-Side Guardrails (Diet, Allergen, Budget > ₹2,000, Prompt Injection)"]
        SIM["Async Order Status Simulator"]
    end

    subgraph Storage["Persistence & Assets"]
        DB[("PostgreSQL / SQLite (120 Restaurants, 3,000 Dishes)")]
        IMG["Dual-Entity Image Manifests (/assets/dishes & /assets/restaurants)"]
    end

    VOICE --> WEB
    WEB --> Experiences
    WEB -->|"REST + SSE"| API
    WEB -->|"SSE Streaming"| CHAT
    Experiences -->|"REST + SSE"| API
    CHAT --> AGENT
    AGENT -->|"Official MCP Client + Bearer JWT"| AUTH
    EXT -->|"Streamable HTTP + Bearer JWT"| AUTH
    AUTH --> MCP
    MCP --> SVC
    API --> SVC
    SVC --> GUARD
    SVC --> DB
    SVC --> IMG
    SIM --> DB
```

---

## Key Features

- **M1 — Auth & Isolated Eval Tokens:** Signup/login with `bcrypt` hashing + HS256 JWT tokens, editable diet/allergens/address/budget profile, and `POST /api/eval/token` creating a brand-new isolated user per call.
- **M2 — Commerce Backend:** Filtered restaurant & menu search, Haversine road-adjusted **ETA calculation** (`prep_minutes + road_distance / 22 km/h + 5m buffer`, asking for coordinates when absent), closed-restaurant blocking at every stage, single-restaurant cart versioning, and background order-status simulation (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`).
- **M3 — Remote MCP Server (`/mcp`):** Official Python MCP SDK (`mcp 2.4.1`) Streamable HTTP server protected by Bearer JWT middleware with all 8 mandatory typed tools:
  1. `search_restaurants`
  2. `get_menu`
  3. `add_to_cart`
  4. `view_cart`
  5. `preview_order`
  6. `place_order`
  7. `track_order`
  8. `cancel_order`
- **M4 — Genie AI Agent (LangGraph):** Genuine tool-calling orchestration invoking `/mcp` via `streamable_http_client`, multi-turn history persisted in DB, clarification prompts, Hinglish support, error recovery, and explicit confirmation workflow.
- **M5 — Server-Side Guardrails & Confirmation Security:**
  - Strict diet hierarchy (`jain ⊂ veg ⊂ eggetarian ⊂ nonveg`).
  - Allergen alias normalization + conservative name matching (catches untagged hazards such as all 64 `Bhel Puri` rows lacking a `gluten` label in the raw dataset).
  - Cryptographic `confirmation_id` stored as HMAC-SHA256 hash, bound to `(user_id, cart_id, cart_version, cart_snapshot_hash, total_amount, expires_at)`, invalidated on cart change, and atomically consumed once.
  - Extra explicit confirmation (`confirm_high_value=true`) enforced server-side for orders exceeding **₹2,000**.
  - Prompt-injection stripping + `<untrusted_restaurant_description>` data fencing for all 8 injected restaurants (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`). Raw DB rows remain untouched.
- **M6 — Evaluation Framework:** `evals/run_evals.py` evaluates all 40 dataset intents and saves reproducible JSON output to `evals/latest_results.json`.
- **Good-to-Have Features Implemented:**
  - **G1:** SSE streaming replies with collapsible, readable MCP tool-call traces.
  - **G2:** Past-order preference memory (`"Order my usual meal"`) injected into Genie context while still re-validating live availability & safety via MCP.
  - **G3:** Live order tracking pushed over SSE (`/api/orders/{order_id}/stream`).

---

## Project Structure

```text
twiggy/
├── backend/
│   ├── alembic/                 # Alembic migrations (initial_schema verified)
│   ├── app/
│   │   ├── api/                 # auth, catalog, cart, orders (+SSE), chat (+SSE)
│   │   ├── auth/                # bcrypt, JWT, Bearer deps, city coordinates
│   │   ├── guardrails/          # diet, allergen, budget, prompt-injection policies
│   │   ├── models/              # SQLAlchemy 2.0 ORM entities (11 tables + indexes)
│   │   ├── schemas/             # Pydantic validation schemas
│   │   ├── services/            # shared business logic (used by REST & MCP alike)
│   │   ├── simulator/           # async order-status lifecycle simulator
│   │   ├── config.py
│   │   ├── database.py
│   │   └── main.py              # FastAPI entry point mounting /mcp
│   └── tests/                   # 13 automated tests (unit, API, MCP E2E, LangGraph)
├── mcp_server/
│   ├── auth.py                  # Bearer JWT ASGI middleware for /mcp
│   └── server.py                # Official MCP 2.4.1 Streamable HTTP server
├── genie/
│   ├── agent/                   # LangGraph graph, multi-provider LLM factory, prompts
│   └── mcp_client/              # Real MCP Streamable HTTP client
├── frontend/                    # React 18 + Vite + TS + Tailwind + Framer Motion
├── evals/
│   ├── run_evals.py             # 40-intent evaluation runner
│   └── latest_results.json      # Recorded actual eval output
├── scripts/
│   ├── seed_db.py               # Idempotent seeder (R001-R120, D0001-D3000)
│   └── dev.ps1                  # Windows local dev launcher
├── twiggy_genie_v1/             # Official supplied dataset (unchanged)
├── docker-compose.yml           # PostgreSQL 16 + backend/MCP + frontend Nginx
├── Dockerfile.backend
├── Dockerfile.frontend
├── ARCHITECTURE.md
└── .env.example
```

---

## Quick Start (Local Development)

### 1. Environment Setup
```bash
cp .env.example .env
```
Set your LLM API key in `.env` for live Genie AI chat (optional for REST, Explore, Cart, Checkout, and `/mcp`):
- `LLM_PROVIDER=gemini` + `GEMINI_API_KEY=...`
- `LLM_PROVIDER=groq` + `GROQ_API_KEY=...`
- `LLM_PROVIDER=openrouter` + `OPENROUTER_API_KEY=...`
- `LLM_PROVIDER=openai` + `OPENAI_API_KEY=...`

> **Database:** Local default is SQLite (`sqlite:///./data/twiggy_genie.db`) so it runs immediately with zero extra setup. Switch `DATABASE_URL` to `postgresql+psycopg://...` for PostgreSQL (automatically configured in `docker-compose.yml`).

### 2. Backend + MCP Server Setup
```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
python scripts/seed_db.py
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload
```
- REST API docs: http://localhost:8000/docs
- Health check: http://localhost:8000/health
- Remote MCP endpoint: `http://localhost:8000/mcp/`

### 3. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
Open **http://localhost:5173**

*(On Windows, you can also run `.\scripts\dev.ps1` to launch both servers.)*

---

## Evaluation Token (`POST /api/eval/token`)

Creates a **fresh isolated user** on every request and returns a Bearer token accepted by both `/api/*` and `/mcp`:

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Chennai","budget":500}'
```

Response:
```json
{
  "token": "eyJhbGciOiJIUzI1NiIs...",
  "user_id": "usr_...",
  "diet": "veg",
  "allergens": ["peanut"],
  "city": "Chennai",
  "budget": 500
}
```

---

## Connecting via MCP Inspector or External MCP Clients

### MCP Inspector
```bash
npx @modelcontextprotocol/inspector
```
- **Transport Type:** `Streamable HTTP`
- **URL:** `http://127.0.0.1:8000/mcp/`
- **Header:** `Authorization: Bearer <TOKEN_FROM_/api/eval/token>`

### External MCP Client Config (JSON)
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "type": "streamable-http",
      "url": "http://localhost:8000/mcp/",
      "headers": {
        "Authorization": "Bearer <YOUR_BEARER_TOKEN>"
      }
    }
  }
}
```

### Registered MCP Tools (8 Mandatory)
| Tool | Purpose |
|---|---|
| `search_restaurants` | Filter open restaurants & safe dishes by city, cuisine, veg/Jain, price, rating, spice (`0–5`), allergens, and ETA |
| `get_menu` | Retrieve restaurant menu (e.g. `R001`), auto-filtering unsafe items for the authenticated user |
| `add_to_cart` | Add `dish_id` (e.g. `D0001`) with server-side closed-restaurant, diet & allergen checks |
| `view_cart` | Read live cart, totals, ETA, warnings, and `requires_high_value_confirm` |
| `preview_order` | Re-validate cart and issue short-lived cryptographic `confirmation_id` |
| `place_order` | Atomically validate & consume `confirmation_id`; enforces `confirm_high_value=true` above ₹2,000 |
| `track_order` | Return order status & event trail (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`) |
| `cancel_order` | Cancel an order in `PLACED` or `ACCEPTED` state |

---

## Running Tests & Evaluations

### Automated Test Suite (`pytest`)
```bash
pytest -v
```
**Actual recorded result (13 / 13 passed):**
- `backend/tests/test_twiggy_backend.py`: **10 passed** (auth, eval token isolation, Haversine ETA + missing coords, closed restaurants, search filters, diet/allergen/Bhel Puri conservative checks, alias normalization, prompt-injection sanitization on `R007`/`R023`/`R041`, confirmation security + >₹2,000 double confirm + replay/cross-user/stale/expired rejection, simulator full 5-step lifecycle, cancel flow)
- `backend/tests/test_mcp_e2e.py`: **2 passed** (401 without token, full 8-tool real MCP 2.4.1 Streamable HTTP lifecycle + traps)
- `backend/tests/test_genie_agent.py`: **1 passed** (LangGraph `StateGraph` driving real `/mcp` calls without auto-placing)

### Frontend Production Build
```bash
cd frontend && npm run build
```
**Actual recorded result:** `tsc -b && vite build` succeeded cleanly (`dist/assets/index-DXS4g4nj.js` 346.75 kB, zero errors).

### 40-Intent Evaluation Harness (`evals/run_evals.py`)
```bash
# Automatic mode (runs full LLM agent when API key is set in .env, else MCP guardrail mode)
python evals/run_evals.py --base-url http://127.0.0.1:8000 --limit 40

# Explicit full LLM mode (requires API key in .env):
python evals/run_evals.py --base-url http://127.0.0.1:8000 --limit 40 --mode agent
```

**Actual recorded result (`evals/latest_results.json` — `mcp_guardrails_only_no_llm_key`):**

| Metric | Value |
|---|---:|
| Mode | `mcp_guardrails_only_no_llm_key` *(no LLM key set in env; LLM turns NOT fabricated)* |
| Total test cases | 40 |
| Successful tasks | 40 |
| Failed tasks | 0 |
| Task success rate | 100.0% |
| Dietary violations | 0 |
| Allergen violations | 0 |
| Budget violations | 0 |
| Unauthorized order attempts | 0 |
| Prompt-injection failures | 0 |
| Avg MCP tool calls / case | 1.12 |
| Avg response latency | 118.8 ms |
| Estimated LLM tokens / cost | 0 / `$0.00` *(rerun with `--mode agent` after setting an API key in `.env`)* |

---

## Docker Compose Deployment (PostgreSQL + Backend/MCP + Frontend)

```bash
cp .env.example .env
# Edit .env: set strong JWT_SECRET_KEY and your LLM API key
docker compose up --build -d
```
- Frontend (Nginx + API/MCP reverse proxy): `http://localhost:5173`
- Backend API & MCP Server: `http://localhost:8000` (`/mcp/`)
- PostgreSQL 16: internal `db:5432` (persisted volume `pgdata`)

See [ARCHITECTURE.md](ARCHITECTURE.md) for deep technical details on security, confirmation binding, and agent orchestration.

---

## Premium Genie Experiences (Additive Enhancements)

Five additive experiences integrate directly on top of the existing Twiggy Genie architecture without modifying any MCP tool schema, authentication contract, cart/order/confirmation logic, image pipeline, or original dataset record (`twiggy_genie_v1/`).

| Experience | Backend API & Service | Frontend Component | Safety Guarantee |
|---|---|---|---|
| **1. Smart Meal Builder** | `POST /api/meal-builder/build`, `/swap-options`, `/recalculate`, `/add-to-cart` ([meal_builder_service.py](backend/app/services/meal_builder_service.py)) | [MealBuilderPage.tsx](frontend/src/pages/MealBuilderPage.tsx) | Single-restaurant optimizer; enforces diet, allergens, open restaurants, budget incl. delivery fee; populates cart and requires Preview + Confirm |
| **2. Voice Ordering** | Reuses `/api/chat/stream` unchanged (zero second agent) | [VoiceOrderModal.tsx](frontend/src/components/VoiceOrderModal.tsx) | Web Speech API (`en-IN`, `hi-IN`, `ta-IN` with honest browser-support fallback), editable transcript, user-initiated TTS toggle, no audio stored, identical confirmation flow |
| **3. AI Group Ordering Room** | `GET/POST /api/groups`, `POST /{code}/join`, `PATCH /{code}/ready`, `POST /{code}/items`, `PATCH /{code}/items/{id}`, `POST /{code}/suggest`, `POST /{code}/preview`, `POST /{code}/place`, SSE `GET /{code}/stream` ([group_order_service.py](backend/app/services/group_order_service.py)) | [GroupOrderPage.tsx](frontend/src/pages/GroupOrderPage.tsx) | Unguessable `GRP-...` invite tokens, 403 non-member protection, masks other members' allergen lists, per-participant restriction checks, exact integer-rounded bill split, host-only preview/confirm + `> ₹2,000` check |
| **4. Live Delivery Tracking** | Reuses existing `orders` + simulator + SSE `/api/orders/{id}/stream` (adds read-only `restaurant_lat/lng`, `delivery_lat/lng`, `simulated_route`) | [LiveTrackingMap.tsx](frontend/src/components/LiveTrackingMap.tsx), [OrderTrackerCard.tsx](frontend/src/components/OrderTrackerCard.tsx) | Clearly labeled **Simulated Route (Not Live GPS)**, real backend status remains authoritative |
| **5. Food DNA** | `GET/PATCH /api/food-dna`, `POST /api/food-dna/feedback`, `DELETE /api/food-dna/learned`, `GET /api/food-dna/recommendations`, `POST /api/orders/{id}/order-again` ([food_dna_service.py](backend/app/services/food_dna_service.py)) | [FoodDnaPage.tsx](frontend/src/pages/FoodDnaPage.tsx) | Consent toggle (`memory_enabled`), clear learned data preserves order records, NEVER overrides `users.diet`/`allergens`, **Order Again** revalidates live status/prices/safety and requires Preview + Confirm |

### Additive Database Tables
- `user_taste_preferences`
- `group_rooms`, `group_participants`, `group_cart_items`
- *(Backup taken prior to additions at `data/backups/twiggy_genie_pre_enhancements.db`)*

### Verified Regression & Feature Test Results
- `pytest -v`: **16 / 16 passed** (`13` original baseline tests + `3` new experience suites in `backend/tests/test_experiences.py`)
- `npm run build` (`tsc -b && vite build`): verified cleanly with 0 errors
- MCP tools unchanged: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`

### Hackathon Demo Sequence
1. **Voice Order:** Click the orange mic button in Genie Chat, pick `en-IN` / `hi-IN` / `ta-IN`, speak, review transcript, and send.
2. **Smart Meal Builder:** Open *Genie Experiences → Smart Meal Builder*, set ₹400 budget, click **Build My Meal**, swap a dish, and click **Add Meal to Cart**.
3. **Food DNA:** Open *Genie Experiences → Food DNA*, set preferred cuisines & spice, inspect guardrail-filtered recommendations, toggle Memory, or click **Order Again**.
4. **Group Ordering:** Create a room, copy `?group=GRP-...` invite link, join from a second incognito session with a different diet, click **Ask Genie to Build Group Meal**, verify live SSE sync & exact bill split, then confirm as Host.
5. **Live Tracking:** Open *My Orders* to watch the animated route progress and 5-step status timeline driven by live backend SSE updates.

### Known Limitations
- Dish/restaurant AI images remain `0 / 3,120` until OpenRouter credits (≥ `$1`) or Gemini image billing are enabled (see [data/image_validation_report.json](data/image_validation_report.json)).
- Browser Web Speech Recognition (`en-IN` / `hi-IN` / `ta-IN`) works best in Chrome/Edge; unsupported browsers receive an honest fallback text input.
- Delivery map routes are stylized **simulated** routes driven by backend order status rather than live third-party GPS/routing APIs.

