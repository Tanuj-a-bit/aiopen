# Architecture

`server.py` (**FastAPI** REST API, SSE streams, auth, and typed Streamable HTTP **MCP** tools at `/mcp`) and `agent.py` (**LangGraph `StateGraph`** streaming tool-calling agent) both sit on top of `core.py` (all business rules and guardrails), backed by **Postgres** (`DATABASE_URL` via `psycopg2-binary`, with automatic SQLite fallback) and the seed JSON in `data/`. The frontend (`static/index.html`) is a **React 18** web app.

- **Guardrails in code (`core.py`)**: Diet (`veg`, `jain`, `eggetarian`, `nonveg`), allergens (with alias normalization, fail-closed on unknown names), city matching, open-hours / `is_open` checks, and `max_total` limits are enforced on every `search`, `add`, `preview`, and `place` call.
- **Confirmation IDs**: Bound to `(user, cart snapshot)`, single-use, 5-minute TTL. `place_order` cannot succeed without a valid `confirmation_id` from `preview_order`. Orders above ₹2,000 return `SECOND_CONFIRMATION_REQUIRED` with a fresh second `confirmation_id` so the user must confirm twice.
- **Prompt-injection defense**: Restaurant `description` fields are never returned by `core.py` (neither to MCP tools, REST endpoints, nor the LLM).
- **Order-status simulator**: Order status (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`) is derived from elapsed time since placement (survives restarts) and pushed to the UI via `/api/orders/{order_id}/stream` SSE.
- **Genie (`agent.py` + `static/index.html`)**: Streams tokens and tool-call traces over `/api/chat` SSE, injects past-order preference memory and IST time-of-day context, asks one clarifying question on ambiguous requests, and gates `place_order` behind `preview_order` + explicit user confirmation.
- **ETA & Totals**: ETA = `prep_minutes` + Haversine travel time at 20 km/h from restaurant to user coordinates (defaults to city centre). Totals are item prices only; SQLite runs in one process (mount a persistent disk when deploying).
