<div align="center">

# 🏗️ Twiggy Genie Architecture

**System Design · Data Model · Code-Enforced Guardrails · Trade-offs**

[![Backend](https://img.shields.io/badge/Backend-FastAPI_%2B_MCP-46E3B7?style=for-the-badge)](https://aiopen-gwnx.onrender.com/api/health)
[![Agent](https://img.shields.io/badge/Agent-LangGraph-FF6B35?style=for-the-badge)](agent.py)
[![Frontend](https://img.shields.io/badge/Frontend-Next.js_15-black?style=for-the-badge&logo=vercel)](https://aiopen-mu.vercel.app)
[![Database](https://img.shields.io/badge/DB-Supabase_Postgres-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white)](supabase_schema.sql)

</div>

---

## 🔄 System Overview

```mermaid
flowchart LR
    U[Browser] --> V[Next.js on Vercel]
    X[Claude / Cursor / Inspector] -->|Bearer token| M
    V -->|REST + SSE| API
    subgraph R[Render service]
        API[FastAPI] --> A[LangGraph agent]
        A -->|tool calls| M[MCP /mcp]
        API --> C[core.py guardrails]
        M --> C
    end
    A --> LLM[Groq / Gemini / OpenRouter]
    C --> DB[(Supabase Postgres)]
```

---

## 🔐 Order Safety Flow

```mermaid
sequenceDiagram
    participant U as User
    participant G as Genie / MCP client
    participant S as Server
    G->>S: preview_order
    S->>S: Check allergens, diet, budget, open hours
    S-->>G: confirmation_id (5 min, single use)
    G->>U: Show preview
    U->>G: yes
    G->>S: place_order(confirmation_id)
    S->>S: Claim ID, re-check cart hash
    S-->>G: Order placed, or rejected
```

Orders above ₹2,000 also need approval from a signed-in web session. External MCP clients without elicitation are not forced to ask the user for smaller orders (see trade-off 3).

---

## 🧩 Core Components

| Layer | File / Dir | Responsibilities |
|---|---|---|
| **API & MCP Server** | [`server.py`](server.py) | Serves REST APIs (`/api/*`), SSE streams (`/api/chat`, `/api/orders/{order_id}/stream`), Google OIDC (`/api/auth/google/*`), and the official Python SDK Streamable HTTP MCP server at `/mcp`. Root `/` redirects (`307`) to `https://aiopen-mu.vercel.app`. |
| **Genie Agent** | [`agent.py`](agent.py) | LangGraph `StateGraph` streaming LLM tokens and MCP tool events live (`stream_mode=["custom", "updates"]`). Enforces stated allergies, unverified allergens, budgets, ETAs, spice levels, named-dish checks, and chat-bound confirmation gates in code. |
| **Guardrails & Commerce** | [`core.py`](core.py) | Single source of truth for diets (`veg`, `jain`, `eggetarian`, `nonveg`), allergen alias normalization & fail-closed missing-allergen checks, city & open-hours rules, Haversine ETA (`prep_minutes + distance / 20 km/h`), SHA-256 `cart_hash` preflight, atomic confirmation claiming (`DELETE ... RETURNING`), group orders, and the order-status simulator. |
| **Web Frontend** | [`web/`](web) | Next.js 15 / React 18 app with home search & 5-filter bar, restaurant menus, cart & high-value approval, group ordering (`/group/[id]`), live SSE order tracking, profile/onboarding, and floating **Ask Genie** voice + chat widget. |

---

## 🗄️ Data Model (`supabase_schema.sql`)

Catalog data is seeded from `data/restaurants.json` (120 restaurants across 6 cities) and `data/dishes.json` (3,000 dishes, 25 per restaurant), while user and order state live in Supabase Postgres with Row Level Security enabled:

| Table | Columns | Purpose |
|---|---|---|
| `users` | `id`, `email`, `password` (scrypt), `token`, `token_expires`, `google_sub`, `onboarding_complete`, `profile` (JSON), `cart` (JSON) | User account, diet/allergens/budget/city/GPS profile, and active cart (`items`, `avoid`, `max_total`). |
| `mcp_tokens` | `token_hash`, `user_id`, `kind`, `expires` | Separates web/OAuth sessions from persistent MCP bearer tokens so web logins and restarts do not revoke MCP clients (password reset revokes all). |
| `sessions` | `id` (SHA-256), `user_id`, `csrf_token`, `expires` | HttpOnly, Secure, SameSite=Lax browser cookie sessions with CSRF tokens. |
| `confirmations` | `id`, `user_id`, `snapshot` (JSON), `chat_id`, `expires` | Single-use 5-minute confirmation bound to `user_id`, `cart_hash`, `total`, and `chat_id`; invalidated on any cart edit or profile change. |
| `orders` | `id`, `user_id`, `body` (JSON), `placed`, `cancelled` | Time-based simulator deriving status (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`) from elapsed time. |
| `group_orders` | `id`, `host_user_id`, `restaurant_id`, `items` (JSON), `expires`, `closed` | Expiring unguessable share links where guest items are validated per-person in `core.py` and only the host can preview/place. |
| `email_otps` & `oauth_states` | `email` / `state`, hashes, `attempts`, `expires` | 10-minute signup/reset OTPs (5-attempt cap) and single-use OIDC PKCE state. |

---

## ⚖️ Key Design Decisions & Trade-offs

1. **Why `confirmation_id` lives in server code (not only in prompts)**
   - LLMs can hallucinate confirmation or be steered by prompt injections. `preview_order` computes a deterministic SHA-256 `cart_hash` (canonical JSON over `items`, `address`, `avoid`, `max_total`, `budget`, `diet`, `allergens`, `city`), runs `preflight_report()` (`allergens`, `diet`, `budget`, `open`), and stores a single-use, 5-minute `confirmation_id` in `confirmations` **only if all checks pass**.
   - `place_order` atomically claims that `confirmation_id` (`DELETE ... RETURNING`), re-runs `preflight_report()`, and rejects stale, changed, or reused confirmations (`CART_CHANGED`, `INVALID_CONFIRMATION`).
   - In Genie chat, `pending_confirmation(uid, chat_id)` binds the preview to that chat session and `gate_order()` blocks `place_order` unless the user's latest message is an explicit `"yes"`.

2. **How Genie decides to ask vs. act**
   - **Closed-city short-circuit**: Before calling the LLM, `city_open_status(city)` checks whether any restaurant in the user's city is open; if none is open, Genie returns the next opening time immediately without asking clarifying questions.
   - **Ask at most once (only when vague)**: Purely vague requests (e.g. `"something nice"`, `"make it two"` with an empty cart) allow `tool_choice="auto"` so the model can ask **one** clarifying question. Once a clarifying question exists in history (`prior_questions >= 1`), or when the user gives any clear constraint (`is_clear_request`: diet, dish, cuisine, budget, spice, ETA, allergens), `agent.py` forces `tool_choice="required"` so Genie searches, adds the best safe match, and previews immediately.
   - **Browsing**: Explicit browse requests (`"show me options"`, `"suggest"`) return up to 3 safe choices with clickable cards and wait for selection.

3. **Web-session CSRF approval for >₹2,000 orders (and non-elicitation MCP clients ≤₹2,000)**
   - For orders above `₹2,000`, `place_order` returns `SECOND_CONFIRMATION_REQUIRED` with `approval_url` (`/cart?approve=<cid>`). An external MCP client cannot self-approve in-band; the user must approve from a signed-in web session with CSRF (`POST /api/orders/approve-high-value`).
   - For orders of `₹2,000` or less, MCP `place_order` uses `ctx.elicit()` when the client declares `ElicitationCapability`; however, an external MCP client that does **not** support elicitation can still call `preview_order` followed by `place_order` in one turn without an interactive prompt.

4. **Profile `budget` warns, while `max_total` blocks**
   - `profile.budget` reports a `Warning:` in `checks.budget` (`over_budget: true`, `budget_warning`) so users are never silently blocked from higher-priced items they explicitly choose, whereas an order-level `max_total` (from `"under ₹300"`) fails `checks.budget` and blocks `preview_order` / `place_order`.

5. **Prompt-injection defense**
   - Restaurant `description` fields are stripped from all `core.py` responses (`dish()`, `restaurant_summary()`), so injected instructions never reach MCP tools, REST endpoints, or the LLM.

6. **Rate limiting behind Vercel**
   - Auth rate limiting uses the peer socket address (`request.client.host`) rather than trusting client-spoofable `X-Forwarded-For`, combined with target `email` so on email-based routes, users behind a shared proxy get separate limits. `/api/auth/demo` and `/api/eval/token` are keyed by peer IP only, so users behind the same proxy share a limit.
