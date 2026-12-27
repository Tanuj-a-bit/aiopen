<div align="center">

# 🍊 Twiggy Genie

**Safe AI Food Ordering · Commerce Backend · Remote Streamable HTTP MCP Server · LangGraph Web Agent**

[![Live Web](https://img.shields.io/badge/Live_App-Vercel-black?style=for-the-badge&logo=vercel)](https://aiopen-mu.vercel.app)
[![Live API & MCP](https://img.shields.io/badge/Backend_%26_MCP-Render-46E3B7?style=for-the-badge&logo=render&logoColor=000)](https://aiopen-gwnx.onrender.com/api/health)
[![Tests](https://github.com/Tanuj-a-bit/aiopen/actions/workflows/test.yml/badge.svg)](https://github.com/Tanuj-a-bit/aiopen/actions/workflows/test.yml)
[![MCP](https://img.shields.io/badge/MCP-Streamable_HTTP-FF6B35?style=for-the-badge)](#exposed-mcp-tools)

*120 restaurants · 3,000 dishes · 6 Indian cities (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune)*

</div>

**Order food by chat, with safety rules enforced in code rather than in the prompt.**

- Dishes with a listed or unverified allergen are blocked.
- A hard spending limit ("under ₹300") blocks checkout.
- Genie places an order only after you reply "yes"; above ₹2,000 also needs web approval.

---

## 🌐 Live Links

| Service | URL | Notes |
|---|---|---|
| **Web App (Vercel)** | https://aiopen-mu.vercel.app | Next.js 15 frontend + **Ask Genie** chat widget |
| **Backend API (Render)** | https://aiopen-gwnx.onrender.com | FastAPI commerce API, LangGraph agent, SSE streams |
| **MCP Endpoint (Vercel)** | `https://aiopen-mu.vercel.app/mcp` | Remote Streamable HTTP MCP (rewritten to Render) |
| **MCP Endpoint (Render)** | `https://aiopen-gwnx.onrender.com/mcp` | Direct remote Streamable HTTP MCP |
| **Health Check** | https://aiopen-mu.vercel.app/api/health | Returns dataset counts, DB status, and OIDC readiness |

---

## 🔑 Test Login (Demo Account & Auth)

1. Open **[https://aiopen-mu.vercel.app/login](https://aiopen-mu.vercel.app/login)**.
2. Click **Try instant demo account** (`POST /api/auth/demo`) to sign in immediately with a fresh vegetarian Bengaluru profile (`allergens: ["peanut"]`, `budget: ₹500`).
3. Or register with **Email + 6-digit OTP** (`/api/signup/send-otp` → `/api/signup/verify-otp`) or **Continue with Google** (OIDC PKCE, `openid email profile` only).
   - New Google users are routed to `/profile?onboarding=1` and blocked from ordering (`PROFILE_NOT_CONFIRMED`) until they confirm their city, diet, allergens, budget, and delivery address.

---

## 🪪 Getting a Test Token (MCP & Eval Contract)

<details>
<summary>Show details</summary>

```bash
curl -X POST https://aiopen-mu.vercel.app/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

- Returns `{"token": "..."}` (valid for 30 days by default via `MCP_TOKEN_TTL_SECONDS`).
- Also works directly at `https://aiopen-gwnx.onrender.com/api/eval/token`.
- `/api/eval/token` is intentionally public (no extra header or secret required) for automated testing: it creates only new isolated users, is rate-limited (`300/min`), and issues expiring tokens. `/api/auth/demo` is also rate-limited (`30/min`).
- Orders above **₹2,000** require approval from a signed-in web session (with CSRF) via `/cart` or `POST /api/orders/approve-high-value` before `place_order` succeeds. An external MCP client without elicitation support cannot be forced by the server to obtain a user `"yes"` for orders of `₹2,000` or less.

</details>

---

## 🧪 MCP Inspector Setup

<details>
<summary>Show details</summary>

1. Run `npx @modelcontextprotocol/inspector`.
2. Set **Transport Type** to **Streamable HTTP**.
3. Set **URL** to `https://aiopen-mu.vercel.app/mcp` (or `https://aiopen-gwnx.onrender.com/mcp`).
4. Add header: `Authorization: Bearer <token>`.
5. Click **Connect**, run `tools/list`, and test `search_restaurants` → `add_to_cart` → `preview_order` → `place_order` → `track_order`.

</details>

---

## 🛠️ Exposed MCP Tools

All 8 tools expose typed Pydantic input and output schemas and enforce safety guardrails in server code (`core.py`, `server.py`):

| Tool | Purpose |
|---|---|
| `search_restaurants` | Filter open, safe dishes (`query`, `cuisine`, `max_price`, `min_rating`, `max_eta`, `min_spice`, `max_spice`, `veg_only`, `avoid_allergens` / `exclude_allergens`, `exclude_names`); returns a `reason` per dish and `relax_suggestions` when empty |
| `get_menu` | Full safe menu of one restaurant (`restaurant_id`), returning structured errors (`RESTAURANT_CLOSED`, `CITY_MISMATCH`, `UNKNOWN_RESTAURANT`) |
| `add_to_cart` | Set dish quantity (`0` removes), persist request-level `avoid_allergens` / `exclude_allergens` and `max_total`, invalidate prior `confirmation_id`s |
| `view_cart` | Current cart items, subtotal/total, `max_total`, `avoiding`, `over_budget`, and `eta_minutes` |
| `preview_order` | Run preflight checks (`allergens`, `diet`, `budget`, `open`), compute SHA-256 `cart_hash`, and issue a single-use 5-minute `confirmation_id` only if all checks pass |
| `place_order` | Atomically claim `confirmation_id` (`DELETE ... RETURNING`), re-run preflight + `cart_hash` verification, use MCP elicitation when supported, and require web-session CSRF approval above ₹2,000 |
| `track_order` | Real-time simulator status (`PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`, or `CANCELLED`) |
| `cancel_order` | Cancel while `PLACED` or `ACCEPTED` (returns `CANCELLATION_NOT_ALLOWED` once `PREPARING` or later) |

---

## ⚙️ Local Setup & `.env.example`

See [`.env.example`](.env.example) for all environment variables (names only, no secrets committed):

```bash
# 1. Install backend dependencies
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Configure environment
cp .env.example .env
# Add GROQ_API_KEY (or GEMINI_API_KEY / OPENROUTER_API_KEY / OPENAI_API_KEY)
# For local dev without Supabase/Postgres, set LOCAL_SQLITE=1

# 3. Run backend (defaults MCP_SELF_URL to http://localhost:${PORT:-8000}/mcp)
LOCAL_SQLITE=1 uvicorn server:app --port 8000 --reload

# 4. Run frontend (second terminal). Without this file it calls the production backend.
echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > web/.env.local
cd web && npm install && npm run dev
```

> **Production Safety**: Without `LOCAL_SQLITE=1` or a remote database (`SUPABASE_URL` + `SUPABASE_SECRET_KEY` or `DATABASE_URL`), `core.py` raises `RuntimeError` so production never silently falls back to SQLite. Set `MCP_SELF_URL=https://aiopen-gwnx.onrender.com/mcp` explicitly on Render. See [`ARCHITECTURE.md`](ARCHITECTURE.md) for the Mermaid system diagram, data model, and design trade-offs.

---

## 📋 Feature Status

<details>
<summary>Show details</summary>

| Requirement | Status | Highlights |
|---|---|---|
| **M1** Auth & Profile | Done | Email OTP signup & anti-enumeration reset, Google OIDC PKCE (`sub`-based, no auto-link), onboarding gate (`PROFILE_NOT_CONFIRMED`), HttpOnly/CSRF sessions |
| **M2** Commerce API | Done | Filters (`cuisine`, `veg`, `price`, `rating`, `ETA = prep + travel` with live `exact_gps`), open-hours/closed rules, time-based order simulator |
| **M3** MCP Server | Done | Streamable HTTP at `/mcp`, 8 typed tools, persistent `mcp_tokens`, SHA-256 `cart_hash` preflight, elicitation + >₹2,000 web CSRF approval |
| **M4** Genie Agent | Done | LangGraph `StateGraph` strictly over `/mcp` (no direct fallback), multi-turn cart edits, ≤1 clarifying question enforced in code, preview + `"yes"` gate |
| **M5** Code Guardrails | Done | Allergen aliases + fail-closed missing data, diets (`veg`, `jain`, `eggetarian`, `nonveg`), `max_total`, `max_eta`, `min_spice >= 4`, prompt-injection stripping |
| **M6** Evals | Done | `eval.py` over `/mcp` with consistent `chat_id`, strict dish/qty/spice/ETA/`ignores_injection`/2nd-confirm checks, redacted logs in `eval_logs/` |
| **G1** Streaming + Tool Trace | Done | Token-by-token SSE streaming with plain-language tool summaries (e.g. `"Searched dishes: 4 found"`) |
| **G2** Preference Memory | Done | Safe, currently open `"Your usual from <restaurant>: <dish>, ₹<price>?"` offer on new chats and `"my usual"` requests |
| **G3** Live Chat Order Tracking | Done | Persistent `localStorage` order ID + auto-reconnecting SSE `/api/orders/{order_id}/stream` keeping `DELIVERED` / `CANCELLED` visible until dismissed |
| **Bonus** Voice & Hinglish | Done | Web Speech API speech-in & speech-out (mute toggle, cancels TTS before mic starts, reads total aloud) + Hinglish ordering/edits/budget/allergies |
| **Bonus** Time & Weather | Done | Open-Meteo weather (2s timeout, time-of-day fallback) powering the `"Suggested now"` row of safe, open dishes (`/api/suggestions`) |
| **Bonus** Group Orders | Done | Expiring unguessable share links (`/group/[id]`) with per-member diet/allergen checks in `core.py` and host-only checkout |

</details>

---

## 🧪 Tests & Evals

Run the automated test suite (`129 passed` locally with `DB_PATH=:memory:`):

```bash
pytest -v
```

Run the 25-intent evaluation (`eval.py` routes through `/mcp` with redacted logs saved to `eval_logs/`):

```bash
python3 eval.py --limit 25 --base-url https://aiopen-mu.vercel.app
python3 eval.py --limit 25 --base-url ""
```

### Eval Results (`openai/gpt-oss-120b` on Groq, 25 intents from `data/intents.json`)

- **Eval on current code**: not yet run.
- **Older baseline (older version of code and grader, `eval_logs/eval_20261226T155241Z.json`)**: `24/25 (96.0%)`, `2` passes needing clarification, `2` constraint violations (`repeated_clarification, no_previewed_cart` on intent 20; `0` safety violations), `2.92` avg tool calls, `48,821 ms` avg latency, `$0.0811` estimated cost.

---

## 🤖 AI Usage Log

- **Antigravity AI coding assistant**: Used to scaffold and iterate on the FastAPI commerce backend, Streamable HTTP MCP server, LangGraph agent, Next.js frontend, security hardening, and automated pytest/MCP SDK test suites.
- **Groq (`openai/gpt-oss-120b`)**: Runtime LLM for Genie tool-calling chat and `eval.py` benchmarks.
