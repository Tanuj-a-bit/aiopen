# Architecture

## Overview

```mermaid
flowchart LR
    U[User / Browser] -->|HTTPS| V[Next.js 15 on Vercel<br/>https://aiopen-mu.vercel.app]
    V -->|Rewrites /api/* & /mcp| R[FastAPI + MCP Server on Render<br/>https://aiopen-gwnx.onrender.com]
    Ext[Claude / Cursor / MCP Inspector] -->|Streamable HTTP + Bearer| R
    R -->|LangGraph StateGraph| A[Genie Agent - agent.py]
    A -->|Streamable HTTP /mcp| R
    A -->|OpenAI-compatible SSE| LLM[Groq / Gemini / OpenRouter]
    R -->|HTTPS REST / SQL| DB[(Supabase Postgres)]
```

## Components

- **`server.py` (FastAPI + Streamable HTTP MCP)**: Serves REST APIs (`/api/*`), SSE streams (`/api/chat`, `/api/orders/{order_id}/stream`), Google OIDC (`/api/auth/google/*`), and the official MCP Python SDK Streamable HTTP server at `/mcp`. Root `/` redirects (`307`) to `https://aiopen-mu.vercel.app`.
- **`agent.py` (LangGraph `StateGraph`)**: Streams LLM tokens and tool events live using LangGraph `stream_mode=["custom", "updates"]`. Extracts stated allergies, unverified allergens, budgets, delivery ETAs, and spice constraints in code, and gates `place_order` behind a single-use `confirmation_id` + explicit user `"yes"`.
- **`core.py` (Business Rules & Guardrails)**: Single source of truth for diet (`veg`, `jain`, `eggetarian`, `nonveg`), allergen alias normalization & fail-closed missing-allergen handling, city & open-hours checks, Haversine ETA (`prep_minutes + distance / 20 km/h`), atomic confirmation claiming (`DELETE ... RETURNING`), and time-based order simulator.
- **`web/` (Next.js 15 / React 18)**: Landing page, restaurant browser, cart, live SSE order tracking, profile/onboarding, login, and floating **Ask Genie** chat widget.

## Data Model

Seeded from `data/restaurants.json` (120 restaurants across 6 cities) and `data/dishes.json` (3,000 dishes, 25 per restaurant), persisted with user state in Supabase (`supabase_schema.sql`):

- `users`: `id`, `email`, `password` (scrypt), `token`, `token_expires`, `google_sub`, `onboarding_complete`, `profile` (JSON: `diet`, `allergens`, `city`, `budget`, `address`, `lat`, `lng`), `cart` (JSON: `items`, `avoid`, `max_total`).
- `mcp_tokens`: `token_hash`, `user_id`, `kind`, `expires` — separates web/OAuth session tokens from persistent MCP bearer tokens so web logins and restarts do not revoke MCP clients (password reset revokes all).
- `sessions`: `id` (hashed), `user_id`, `csrf_token`, `expires` — HttpOnly, Secure, SameSite=Lax cookie sessions.
- `confirmations`: `id`, `user_id`, `snapshot`, `expires` — single-use, 5-minute TTL, invalidated on any cart edit or profile update (`update_profile`).
- `orders`: `id`, `user_id`, `body`, `placed`, `cancelled` — status (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`) derived from elapsed time.
- `email_otps` & `oauth_states`: 10-minute signup/reset OTPs (5-attempt cap) and single-use PKCE/OAuth state.

## Key Design Decisions & Trade-offs

1. **Why `confirmation_id` lives in server code (not only in prompts)**:
   - LLMs can hallucinate confirmation or be steered by prompt injections. `preview_order` computes a deterministic SHA-256 `cart_hash` (canonical JSON over `items`, `address`, `avoid`, `max_total`, `budget`, `diet`, `allergens`, `city`), runs `preflight_report()` (`allergens`, `diet`, `budget`, `open`), and stores a single-use, 5-minute `confirmation_id` in `confirmations` **only if all checks pass**.
   - `place_order` atomically claims that `confirmation_id` (`DELETE ... RETURNING`), re-runs `preflight_report()`, and rejects stale, changed, or reused confirmations (`CART_CHANGED`, `INVALID_CONFIRMATION`).
   - In Genie chat, `pending_confirmation(uid, chat_id)` binds the preview to that chat session and `gate_order()` blocks `place_order` unless the user's latest message is an explicit `"yes"`.

2. **How Genie decides to ask vs. act**:
   - **Closed-city short-circuit**: Before calling the LLM, `city_open_status(city)` checks whether any restaurant in the user's city is open; if none is open, Genie returns the next opening time immediately without asking clarifying questions.
   - **Ask at most once (only when vague)**: Purely vague requests (e.g. `"something nice"`, `"make it two"` with an empty cart) allow `tool_choice="auto"` so the model can ask **one** clarifying question. Once a clarifying question exists in history (`prior_questions >= 1`), or when the user gives any clear constraint (`is_clear_request`: diet, dish, cuisine, budget, spice, ETA, allergens), `agent.py` forces `tool_choice="required"` so Genie searches, adds the best safe match, and previews immediately.
   - **Browsing**: Explicit browse requests (`"show me options"`, `"suggest"`) return up to 3 safe choices with clickable cards and wait for selection.

3. **Web-session CSRF approval for >₹2,000 orders (and non-elicitation MCP clients ≤₹2,000)**:
   - For orders above `₹2,000`, `place_order` returns `SECOND_CONFIRMATION_REQUIRED` with `approval_url` (`/cart?approve=<cid>`). An external MCP client cannot self-approve in-band; the user must approve from a signed-in web session with CSRF (`POST /api/orders/approve-high-value`).
   - For orders of `₹2,000` or less, MCP `place_order` uses `ctx.elicit()` when the client declares `ElicitationCapability`; however, an external MCP client that does **not** support elicitation can still call `preview_order` followed by `place_order` in one turn without an interactive prompt.

4. **Profile `budget` warns, while `max_total` blocks**: `profile.budget` reports a `Warning:` in `checks.budget` (`over_budget: true`, `budget_warning`) so users are never blocked from higher-priced items they explicitly choose, whereas an order-level `max_total` (from `"under ₹300"`) fails `checks.budget` and blocks `preview_order` / `place_order`.

5. **Prompt-injection defense**: Restaurant `description` fields are stripped from all `core.py` responses (`dish()`, `restaurant_summary()`), so injected instructions never reach MCP tools, REST endpoints, or the LLM.

6. **Rate limiting behind Vercel**: Auth rate limiting uses the peer socket address (`request.client.host`) rather than trusting client-spoofable `X-Forwarded-For`, combined with target `email` so users behind a shared Vercel proxy do not exhaust each other's limits.
