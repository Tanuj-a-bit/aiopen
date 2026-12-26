# Twiggy Genie

AI food-ordering commerce backend, remote Streamable HTTP **MCP server** (`/mcp`), and **Genie** streaming web agent (`/`).

- **Live App**: https://aiopen-gwnx.onrender.com
- **Health Check**: https://aiopen-gwnx.onrender.com/api/health
- **MCP Endpoint**: `https://aiopen-gwnx.onrender.com/mcp` (Streamable HTTP, `Authorization: Bearer <token>`)

## Tech Stack

- **Frontend**: **Next.js 15** (App Router, React 18, Tailwind CSS) in `web/` — landing page, restaurant menu, cart, live order tracking, profile/onboarding, login, and persistent floating **Ask Genie** chat widget
- **Backend**: Python **FastAPI** + official MCP Python SDK (`mcp>=1.12,<2`)
- **Database**: **Supabase** (via `SUPABASE_URL` + `SUPABASE_SECRET_KEY`, schema in `supabase_schema.sql`) or direct Postgres (`DATABASE_URL` via `psycopg2-binary`), with SQLite `:memory:` strictly for pytest
- **Agent**: **LangGraph** (`StateGraph`) calling Twiggy's own `/mcp` endpoint with code-enforced guardrails & confirmation gates
- **Auth & Security**: Google Sign-In (OIDC Authorization Code + PKCE, scopes `openid email profile` only), `sub`-based identity (no auto-link), HttpOnly/Secure/SameSite=Lax server-side sessions, CSRF double-submit protection, login rate limiting, and security headers
- **LLM**: Groq (`openai/gpt-oss-120b`), Gemini (`gemini-3.5-flash-lite`), OpenRouter, or OpenAI

## Quickstart

```bash
pip install -r requirements.txt
export GEMINI_API_KEY=...   # or GROQ_API_KEY, OPENROUTER_API_KEY, OPENAI_API_KEY
uvicorn server:app --port 8000
```

Open `http://localhost:8000` for the **Genie** web app (streaming chat, visible tool-call trace, live cart, restaurant browser, live SSE order tracking, voice input, and Hinglish support).

## Getting a Test Token (MCP & API)

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Returns `{"token": "..."}`.

## Connecting an MCP Client

- **Transport**: Streamable HTTP
- **URL**: `http://localhost:8000/mcp`
- **Header**: `Authorization: Bearer <token>`
- **MCP Inspector**: `npx @modelcontextprotocol/inspector`
- **Exposed Tools**: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`
- **Token Expiry**: Eval & MCP bearer tokens expire after 30 days (`MCP_TOKEN_TTL_SECONDS`) and are rejected once expired.
- **Cart & Order Reliability**: `add_to_cart` supports quantity updates (`0` removes) and invalidates any prior `confirmation_id`; `place_order` is serialized per user to prevent duplicate orders; structured errors return `code`, `message`, and `next_step`.

## REST API

- `POST /api/eval/token`, `POST /api/signup`, `POST /api/login`
- `GET /api/health`, `GET /api/me`, `PATCH /api/me`
- `GET /api/restaurants`, `GET /api/restaurants/{restaurant_id}/menu`, `GET /api/dishes`
- `GET /api/cart`, `POST /api/cart/items`, `DELETE /api/cart`
- `POST /api/orders/preview`, `GET /api/orders`, `POST /api/orders`, `GET /api/orders/{order_id}`, `POST /api/orders/{order_id}/cancel`, `GET /api/orders/{order_id}/stream` (SSE)
- `POST /api/chat` (SSE streaming Genie agent)

## Tests & Evals

```bash
pytest -v
python eval.py --limit 25
```

Observed results (`openai/gpt-oss-120b` on Groq, `python3 eval.py --limit 25`):
- **Intents run**: `25`
- **Task success**: `18/25 (72.0%)`
- **Constraint violations**: `7` (all 7 were `no_previewed_cart` on intents 5, 6, 9, 13, 15, 16, 20 where the model searched/replied with options without calling `add_to_cart` + `preview_order`; `0` safety, allergen, diet, injection, or premature-order violations)
- **Avg tool calls**: `1.60`
- **Avg latency**: `31,443 ms` (includes `429` free-tier rate-limit retry sleeps)
- **Estimated total cost**: `$0.0496`
