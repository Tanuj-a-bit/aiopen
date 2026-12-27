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

## Key Design Trade-offs

1. **Web-session CSRF approval for >₹2,000 orders**: When `total > 2000`, `place_order` returns `SECOND_CONFIRMATION_REQUIRED` with a fresh `confirmation_id` (`second: true`, `second_approved: false`) and `approval_url` (`/cart?approve=<cid>`). An external MCP client cannot self-approve this second confirmation in-band; the user must approve it from a signed-in web session with CSRF (`POST /api/orders/approve-high-value` or the Approve button in `web/src/app/cart/page.tsx`) before `place_order` succeeds.
2. **Profile `budget` only warns, while `max_total` blocks**: `profile.budget` sets `over_budget: true` and a `budget_warning` on `preview_order` so users are never silently hidden from higher-priced items they explicitly choose, whereas an order-level `max_total` (from `"under ₹300"`) is hard-enforced in `core.check()`.
3. **Prompt-injection defense**: Restaurant `description` fields are stripped from all `core.py` responses (`dish()`, `restaurant_summary()`), so injected instructions in restaurant data never reach MCP tools, REST endpoints, or the LLM.
4. **Rate limiting behind Vercel**: Auth rate limiting uses the peer socket address (`request.client.host`) rather than trusting client-spoofable `X-Forwarded-For`, combined with target `email` so users behind a shared Vercel proxy do not exhaust each other's limits.
