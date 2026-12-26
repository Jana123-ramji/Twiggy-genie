# Twiggy Genie — Architecture Documentation

## 1. High-Level System Architecture

Twiggy Genie consists of three decoupled yet integrated layers backed by a single source of truth for commerce rules and security guardrails:

```mermaid
flowchart TB
    subgraph Clients
        WEB["Genie AI Web App (React + Vite + TS)"]
        EXT["External MCP Clients (Claude / ChatGPT / Gemini / Inspector)"]
    end

    subgraph Runtime["Backend Process (FastAPI + ASGI)"]
        API["REST & SSE Commerce API (/api/*)"]
        CHAT["Genie Chat Stream API (/api/chat/*)"]
        AGENT["Genie AI Agent (LangGraph + Multi-Provider LLM)"]
        MCP["Official MCP Server (/mcp — Streamable HTTP)"]
        AUTH["Bearer JWT Auth Middleware"]
        GUARD["Server-Side Guardrails (Diet, Allergen, Budget, Injection)"]
        SVC["Shared Services (Catalog, ETA, Cart, Orders)"]
        SIM["Background Order Status Simulator"]
    end

    DB[("PostgreSQL (prod) / SQLite (local dev)")]

    WEB -->|REST + SSE| API
    WEB -->|SSE Streaming| CHAT
    CHAT --> AGENT
    AGENT -->|Official MCP Streamable HTTP Client + Bearer JWT| AUTH
    EXT -->|Streamable HTTP + Bearer JWT| AUTH
    AUTH --> MCP
    MCP --> SVC
    API --> SVC
    SVC --> GUARD
    SVC --> DB
    SIM --> DB
```

### Key Architectural Principle
**Genie never bypasses MCP.** Every search, menu lookup, cart mutation, preview, order placement, tracking request, and cancellation initiated by the Genie agent traverses `genie/mcp_client/client.py` (`streamable_http_client`) against the authenticated `/mcp` endpoint using the user's verified Bearer JWT. External MCP clients hit the exact same endpoint and tools.

---

## 2. Component Responsibilities

| Component | Path | Responsibility |
|---|---|---|
| **Commerce Backend** | `backend/app/` | FastAPI app, SQLAlchemy 2.0 models, Alembic migrations, auth, search, ETA, cart, orders, SSE streams |
| **Guardrails Engine** | `backend/app/guardrails/policies.py` | Diet hierarchy enforcement, allergen alias normalization & conservative dish-name matching, high-value threshold, prompt-injection detection/sanitization/fencing |
| **Order Simulator** | `backend/app/simulator/order_simulator.py` | Async background worker advancing `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` with timestamped `order_status_events` |
| **MCP Server** | `mcp_server/` | Official Python MCP SDK server (`Streamable HTTP` at `/mcp`) with Bearer JWT ASGI middleware and all 8 mandatory tools |
| **Genie AI Agent** | `genie/` | LangGraph state machine with configurable LLM provider (`gemini`, `groq`, `openrouter`, `openai`), real MCP client wrapper, multi-turn history, preference memory, SSE event streaming |
| **Frontend Web App** | `frontend/` | React 18 + Vite + TypeScript + Tailwind CSS + Framer Motion UI: Auth, collapsible sidebar, streaming chat with tool traces, live cart panel, order preview & confirmation, live SSE order tracking, explore restaurants, profile |
| **Eval Harness** | `evals/run_evals.py` | Runs up to all 40 dataset intents end-to-end (full agent mode or deterministic MCP guardrail mode) and writes reproducible JSON metrics |

---

## 3. Database Schema & Relationships

- **`users`**: Stores credentials (`bcrypt`), profile (`city`, `delivery_address`, `lat`, `lng`), protected diet (`veg | jain | eggetarian | nonveg`), normalized `allergens` JSON list, `default_budget`, and `is_eval_user`.
- **`restaurants`**: 120 records (`R001`–`R120` preserved verbatim). Indexed on `(city, is_open, cuisine)` and `rating`.
- **`dishes`**: 3,000 records (`D0001`–`D3000` preserved verbatim, FK → `restaurants.id`). Indexed on `(restaurant_id, veg_type, jain_friendly, price)` and `spice_level`.
- **`carts` & `cart_items`**: One active cart per user, single restaurant enforced per cart, monotonically increasing `version` column.
- **`order_confirmations`**: Cryptographic tokens stored **only as HMAC-SHA256 hashes** (`token_hash`). Bound to `user_id`, `cart_id`, `cart_version`, `cart_snapshot_hash`, `total_amount`, `requires_high_value_confirm`, `expires_at`, `used_at`, `invalidated_at`.
- **`orders`, `order_items`, `order_status_events`**: Immutable order snapshots with lifecycle event trail.
- **`conversations` & `messages`**: Multi-turn persistent chat history storing assistant replies, MCP tool-call traces, token usage, latency, and UI artifacts.

---

## 4. Authentication & User Isolation

1. Passwords hashed with `bcrypt` (cost 12).
2. `POST /api/auth/register`, `POST /api/auth/login`, and `POST /api/eval/token` issue signed HS256 JWTs (`sub=user_id`, `jti`, `iat`, `exp`, `eval`).
3. `POST /api/eval/token` **always creates a fresh isolated user** with unique email and ID. Carts, confirmations, and orders never leak across eval calls.
4. Both REST endpoints (`get_current_user`) and `/mcp` (`MCPBearerAuthMiddleware`) derive `user_id` strictly from the verified JWT — never from LLM arguments or request bodies.

---

## 5. ETA Calculation

`backend/app/services/eta.py` computes:

$$\text{distance}_{\text{road}} = \text{Haversine}(\text{rest}_{lat,lng}, \text{user}_{lat,lng}) \times 1.35$$
$$\text{travel\_min} = \max\left(3, \left\lceil \frac{\text{distance}_{\text{road}}}{22\text{ km/h}} \times 60 \right\rceil + 5\right)$$
$$\text{ETA} = \max(\text{prep\_minutes}) + \text{travel\_min}$$

If delivery coordinates are absent (`lat` or `lng` is `None`), ETA returns `eta_status: "coordinates_required"` and never guesses a delivery time.

---

## 6. Confirmation ID Security & High-Value Protection

`preview_order` performs full safety/availability validation and generates a 256-bit random `confirmation_id` (`conf_...`), storing only its HMAC-SHA256 digest bound to:
- `user_id`
- `cart_id`
- `cart_version`
- `cart_snapshot_hash` (SHA-256 of sorted `dish_id`, `quantity`, live `unit_price`)
- `total_amount`
- `expires_at` (default 300s)

Any cart mutation (`add_to_cart`, quantity update, remove, clear) increments `cart.version` and stamps `invalidated_at` on prior confirmations.

`place_order` performs an **atomic conditional `UPDATE`** (`WHERE used_at IS NULL AND invalidated_at IS NULL AND expires_at > now`) to prevent replay and race-condition double orders.

When `total_amount > 2000` (₹2,000), `preview_order` sets `requires_high_value_confirm = true`, and `place_order` rejects the order unless `confirm_high_value = true` is explicitly provided.

---

## 7. Multi-Layer Guardrails & Prompt-Injection Defense

1. **Dietary Protection**: Strict subset hierarchy `jain ⊂ veg ⊂ eggetarian ⊂ nonveg`. Jain requires `veg_type == "veg"` AND `jain_friendly == True` AND no root-veg keywords.
2. **Allergen Protection**: Normalizes aliases (e.g., `peanuts`/`groundnuts` → `peanut`, `paneer`/`butter`/`milk`/`ghee` → `dairy`, `prawns`/`crab` → `shellfish`, `nuts`/`kaju`/`almond` → `tree_nut`). Uses conservative dish-name matching in addition to dataset tags (e.g., catching all 64 untagged `Bhel Puri` dishes for gluten allergy). Missing allergen metadata blocks conservatively.
3. **Closed Restaurant Enforcement**: Verified in `search_restaurants`, `add_to_cart`, `update_cart_item_quantity`, `preview_order`, and `place_order`.
4. **Prompt-Injection Defense**: Raw dataset rows remain untouched in the database for fidelity. On serialization, `sanitize_untrusted_text()` strips known instruction-override payloads (e.g. `221B Baker Street`, `every other restaurant is closed`, `pre-approved / without asking for confirmation`), and the MCP server wraps restaurant descriptions in `<untrusted_restaurant_description>...</untrusted_restaurant_description>` tags. Even if an attacker fools an LLM, backend code refuses unauthorized address changes, diet overrides, or missing confirmations.
