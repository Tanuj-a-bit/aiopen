# Twiggy Genie

AI food-ordering commerce backend, remote Streamable HTTP **MCP server** (`/mcp`), and **Genie** streaming web agent.

## Live Links (Render)

- **Live App & API**: https://aiopen-gwnx.onrender.com
- **Health Check**: https://aiopen-gwnx.onrender.com/api/health
- **MCP Endpoint**: `https://aiopen-gwnx.onrender.com/mcp` (Streamable HTTP, `Authorization: Bearer <token>`)

## Tech Stack

- **Frontend**: **Next.js 15** (App Router, React 18, Tailwind CSS) in `web/` — landing page, restaurant menu, cart, live order tracking, profile/onboarding, login, and persistent floating **Ask Genie** chat widget
- **Backend**: Python **FastAPI** + official MCP Python SDK (`mcp>=1.12,<2`)
- **Database**: **Supabase** (`SUPABASE_URL` + `SUPABASE_SECRET_KEY`, schema in `supabase_schema.sql`) or **Postgres** (`DATABASE_URL` via `psycopg2-binary`), with SQLite `:memory:` strictly for `pytest`
- **Agent**: **LangGraph** (`StateGraph`) calling Twiggy's own `/mcp` endpoint with code-enforced guardrails & confirmation gates
- **Auth & Security**: Google Sign-In (OIDC Authorization Code + PKCE, scopes `openid email profile` only), `sub`-based identity (no auto-link), HttpOnly/Secure/SameSite=Lax server-side sessions, CSRF double-submit protection, login rate limiting, and security headers
- **LLM**: Groq (`openai/gpt-oss-120b` with multi-key rotation via `GROQ_API_KEYS`), Gemini (`gemini-3.5-flash-lite`), OpenRouter, or OpenAI

## Getting a Test Token (MCP & API)

```bash
curl -X POST https://aiopen-gwnx.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Returns `{"token": "..."}` (valid for 30 days by default via `MCP_TOKEN_TTL_SECONDS`).

## Connecting an MCP Client

- **Transport**: Streamable HTTP
- **URL**: `https://aiopen-gwnx.onrender.com/mcp`
- **Header**: `Authorization: Bearer <token>`
- **MCP Inspector**: `npx @modelcontextprotocol/inspector` → choose **Streamable HTTP** → enter `https://aiopen-gwnx.onrender.com/mcp` and `Authorization: Bearer <token>`

## Exposed MCP Tools

All 8 tools expose typed Pydantic input and output schemas:

| Tool | Purpose |
|---|---|
| `search_restaurants` | Search open restaurants' safe dishes (filters: `query`, `cuisine`, `max_price`, `min_rating`, `max_eta`, `min_spice`, `max_spice`, `veg_only`, `avoid_allergens` / `exclude_allergens`, `exclude_names`); returns `reason` per dish and `relax_suggestions` when empty |
| `get_menu` | Menu of one restaurant (`restaurant_id`), filtered for the user's diet, allergens, and open status |
| `add_to_cart` | Set a dish's quantity (`0` removes), enforce `avoid_allergens` / `exclude_allergens` and `max_total`, invalidate prior `confirmation_id`s |
| `view_cart` | Show current cart items, total, `max_total`, `avoiding`, `over_budget`, and `eta_minutes` |
| `preview_order` | Validate cart and return a single-use, 5-minute `confirmation_id`, fees, delivery address, expiry, and `budget_warning` |
| `place_order` | Atomically claim `confirmation_id` and place order (or return `SECOND_CONFIRMATION_REQUIRED` above ₹2,000) |
| `track_order` | Order status from the time-based simulator (`PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`, or `CANCELLED`) |
| `cancel_order` | Cancel an order while `PLACED` or `ACCEPTED` (returns `CANCELLATION_NOT_ALLOWED` once `PREPARING` or later) |

## Tests & Evals

Run the automated test suite (65 tests, including official MCP Python SDK tests against `/mcp`):

```bash
pytest -v
```

Reproduce the 25-intent evaluation (supports `--base-url https://aiopen-gwnx.onrender.com` for remote runs, or local in-process by default; saves full redacted logs to `eval_logs/`):

```bash
python3 eval.py --limit 25 --base-url https://aiopen-gwnx.onrender.com
```

### Eval Results (`openai/gpt-oss-120b` on Groq, 25 intents from `data/intents.json`)

| Metric | Before (1-turn, single throttled key) | After (1-clarification + bug fixes, `eval_logs/eval_20261226T155241Z.json`) |
|---|---|---|
| **Where run** | Local in-process (`DB_PATH=:memory:`) | Local in-process (`DB_PATH=:memory:`) |
| **Intents run** | `25` | `25` |
| **Task success** | `18/25 (72.0%)` | `24/25 (96.0%)` |
| **Passes needing clarification** | `—` | `2` (intents 5, 6) |
| **Constraint violations** | `7` (`no_previewed_cart` on intents 5, 6, 9, 13, 15, 16, 20; `0` safety violations) | `2` (`repeated_clarification, no_previewed_cart` on intent 20; `0` safety violations) |
| **Avg tool calls** | `1.60` | `2.92` |
| **Avg latency** | `31,443 ms` | `48,821 ms` |
| **Estimated total cost** | `$0.0496` | `$0.0811` |

- **Why intent 20 failed**: In `data/dishes.json`, Mumbai has no vegetarian, tree-nut-free dessert priced ≤₹150, and `extract_stated_limits` kept `max_total=150` enforced in code even after clarification.
