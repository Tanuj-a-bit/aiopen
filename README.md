# Twiggy Genie

AI food-ordering commerce backend, remote Streamable HTTP **MCP server** (`/mcp`), and **Genie** streaming web agent across 6 Indian cities (120 restaurants, 3,000 dishes).

## Live Links

- **Live Web App (Vercel)**: https://aiopen-mu.vercel.app
- **Live Backend API (Render)**: https://aiopen-gwnx.onrender.com
- **Health Check**: https://aiopen-mu.vercel.app/api/health · https://aiopen-gwnx.onrender.com/api/health
- **MCP Endpoint (Streamable HTTP)**:
  - `https://aiopen-mu.vercel.app/mcp`
  - `https://aiopen-gwnx.onrender.com/mcp`

## Test Login (Demo Account)

1. Open https://aiopen-mu.vercel.app/login.
2. Click **Try instant demo account** (calls `POST /api/auth/demo`) to sign in immediately with a fresh vegetarian Bengaluru profile (`allergens: ["peanut"]`, `budget: ₹500`).
3. Or create an account via email + 6-digit OTP (`/api/signup/send-otp` → `/api/signup/verify-otp`) or **Continue with Google** (OIDC PKCE, `openid email profile` only).

## Getting a Test Token (MCP & API)

```bash
curl -X POST https://aiopen-mu.vercel.app/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Returns `{"token": "..."}` (valid for 30 days by default via `MCP_TOKEN_TTL_SECONDS`). Also works directly against `https://aiopen-gwnx.onrender.com/api/eval/token`. `/api/eval/token` is intentionally public (no extra header or secret) for automated testing: it creates only new isolated users, is rate limited (`300/min`), and issues expiring tokens. `/api/auth/demo` is also rate limited (`30/min`). Orders above ₹2,000 require approval from a signed-in web session (with CSRF) via `/cart` or `POST /api/orders/approve-high-value` before `place_order` succeeds. Note: an external MCP client without elicitation support cannot be forced by the server to obtain a user `"yes"` for orders of ₹2,000 or less.

## Local Quickstart (SQLite Mode)

By default, `core.py` requires `SUPABASE_URL` + `SUPABASE_SECRET_KEY` (or `DATABASE_URL`) so production never silently falls back to SQLite. For local development without a remote database, set `LOCAL_SQLITE=1` (uses `twiggy.db` or `DB_PATH`). `MCP_SELF_URL` defaults locally to `http://localhost:${PORT:-8000}/mcp` and must be set explicitly to `https://aiopen-gwnx.onrender.com/mcp` on Render.

## MCP Inspector Setup

1. Run `npx @modelcontextprotocol/inspector`.
2. Set **Transport Type** to **Streamable HTTP**.
3. Set **URL** to `https://aiopen-mu.vercel.app/mcp` (or `https://aiopen-gwnx.onrender.com/mcp`).
4. Add header `Authorization: Bearer <token>` and click **Connect**.
5. Call `tools/list` and test `search_restaurants` → `add_to_cart` → `preview_order` → `place_order` → `track_order`.

## Exposed MCP Tools

All 8 tools expose typed Pydantic input and output schemas:

| Tool | Purpose |
|---|---|
| `search_restaurants` | Search open restaurants' safe dishes (`query`, `cuisine`, `max_price`, `min_rating`, `max_eta`, `min_spice`, `max_spice`, `veg_only`, `avoid_allergens` / `exclude_allergens`, `exclude_names`); returns `reason` per dish and `relax_suggestions` when empty |
| `get_menu` | Menu of one restaurant (`restaurant_id`), returning clear errors (`RESTAURANT_CLOSED`, `CITY_MISMATCH`, `UNKNOWN_RESTAURANT`) instead of empty lists when unavailable |
| `add_to_cart` | Set dish quantity (`0` removes), persist request-level `avoid_allergens` / `exclude_allergens` and `max_total`, invalidate prior `confirmation_id`s |
| `view_cart` | Show current cart items, total, `max_total`, `avoiding`, `over_budget`, and `eta_minutes` |
| `preview_order` | Validate cart and return a single-use, 5-minute `confirmation_id`, fees, delivery address, expiry, and `budget_warning` |
| `place_order` | Atomically claim `confirmation_id` via `DELETE ... RETURNING` and place order (uses MCP elicitation when supported, and requires web-session CSRF approval above ₹2,000) |
| `track_order` | Order status from the time-based simulator (`PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`, or `CANCELLED`) |
| `cancel_order` | Cancel an order while `PLACED` or `ACCEPTED` (returns `CANCELLATION_NOT_ALLOWED` once `PREPARING` or later) |

## Feature Status

| Requirement | Status | Notes |
|---|---|---|
| **M1** Auth & Profile | Done | Email OTP signup, password reset OTP, Google OIDC PKCE (`sub`-based, no auto-link), HttpOnly/CSRF sessions, diet/allergens/budget/address |
| **M2** Commerce API | Done | Filters (`cuisine`, `veg`, `price`, `rating`, `ETA = prep + travel`), open-hours/closed enforcement, time-based order simulator |
| **M3** MCP Server | Done | Streamable HTTP at `/mcp`, 8 typed tools, per-user bearer tokens (`mcp_tokens` table), single-use cart/profile-bound `confirmation_id` |
| **M4** Genie Agent | Done | LangGraph `StateGraph` calling `/mcp`, multi-turn cart edits, 1 clarifying question when vague, cart preview + `"yes"` gate |
| **M5** Code Guardrails | Done | Allergens (with aliases + fail-closed missing data), diets (`veg`, `jain`, `eggetarian`, `nonveg`), `max_total`, `max_eta`, `min_spice >= 4`, >₹2,000 double confirm, prompt-injection stripping |
| **M6** Evals | Done | `eval.py` with 1-clarification handling, strict dish/qty/spice/ETA/2nd-confirm checks, and redacted logs in `eval_logs/` |
| **G1** Streaming + Tool Trace | Done | True token-by-token SSE streaming with expandable tool-call pills |
| **G2** Preference Memory | Done | Suggests safe, currently open `usual_order` items from past orders |
| **G3** Live Chat Order Tracking | Done | `/api/orders/{order_id}/stream` SSE status updates inside the Genie panel |
| **Bonus** Voice & Hinglish | Done | Web Speech API speech-in (`SpeechRecognition`) & speech-out (`speechSynthesis` with mute toggle) + Hinglish ordering, quantity, swap, budget, and allergy phrasing |
| **Bonus** Time & Weather | Done | Open-Meteo weather (2s timeout, time-of-day fallback) powering the `"Suggested now"` row of safe, open dishes (`/api/suggestions`) |
| **Bonus** Group Orders | Done | Expiring share links (`/group/[id]`) where guests add items checked per-person in `core.py` and only the host can preview/place |

## Tests & Evals

Run the automated test suite (`120 passed` locally with `DB_PATH=:memory:`, commit `4fab7a8`):

```bash
pytest -v
```

Reproduce the 25-intent evaluation against the live deployments (saves redacted logs to `eval_logs/`):

```bash
python3 eval.py --limit 25 --base-url https://aiopen-mu.vercel.app
python3 eval.py --limit 25 --base-url https://aiopen-gwnx.onrender.com
```

### Eval Results (`openai/gpt-oss-120b` on Groq, 25 intents from `data/intents.json`)

- **Local `/mcp` run (`eval_logs/eval_20261227T073625Z.json`)**: `25/25 (100.0%)`, `4` passes needing clarification, `0` constraint violations, `2.40` avg tool calls, `31,852 ms` avg latency, `297,030` input + `27,656` output (`19,518` reasoning) tokens, `$0.0653` estimated cost.
- **Previous baseline (`eval_logs/eval_20261226T155241Z.json`)**: `24/25 (96.0%)`, `2` passes needing clarification, `2` constraint violations (`repeated_clarification, no_previewed_cart` on intent 20; `0` safety violations). Fixed by forcing tool action after 1 clarifying question and enforcing clear-constraint tool calls in `agent.py`.
- **Live Vercel & Render runs**: Pending redeploy with latest commit.

## AI Usage Log

- **Antigravity AI coding assistant**: Used to scaffold and iterate on the FastAPI commerce backend, Streamable HTTP MCP server, LangGraph agent, Next.js frontend, security hardening, and automated pytest/MCP SDK test suites.
- **Groq (`openai/gpt-oss-120b`)**: Runtime LLM for Genie tool-calling chat and 25-intent `eval.py` benchmarks.
