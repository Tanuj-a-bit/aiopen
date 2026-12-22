"""Twiggy Genie FastAPI backend + Streamable HTTP MCP server (/mcp)."""
import asyncio, json
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from mcp.server.fastmcp import Context, FastMCP
from pydantic import BaseModel
import agent, core

STATIC = Path(__file__).parent / "static"

class Dish(BaseModel):
    dish_id: str; name: str; restaurant_id: str; restaurant: str; cuisine: str; price: int
    spice_level: int; allergens: list[str]; rating: float; eta_minutes: int
class Dishes(BaseModel):
    dishes: list[Dish]
class Line(Dish):
    quantity: int
class Cart(BaseModel):
    items: list[Line]; total: int; max_total: int | None; avoiding: list[str]; over_budget: bool; eta_minutes: int
class Preview(Cart):
    confirmation_id: str; needs_second_confirmation: bool
class Placed(BaseModel):
    status: str; total: int; message: str; order_id: str | None = None; confirmation_id: str | None = None
class Order(BaseModel):
    order_id: str; status: str; total: int

mcp = FastMCP("twiggy", host="0.0.0.0", stateless_http=True, json_response=True, instructions=
    "Food ordering. Pass the user's stated allergies and price limit to add_to_cart. Ask one question if the request "
    "is vague. Show preview_order to the user and wait for an explicit yes before place_order.")

def uid(ctx: Context) -> int:
    header = ctx.request_context.request.headers.get("authorization", "")
    user = core.auth(header.removeprefix("Bearer "))
    if not user: raise ValueError("Unauthorized")
    return user

def req_uid(request: Request) -> int:
    header = request.headers.get("authorization", "")
    user = core.auth(header.removeprefix("Bearer ")) if header.startswith("Bearer ") else None
    if not user: raise PermissionError("Unauthorized")
    return user

@mcp.tool()
def search_restaurants(ctx: Context, query: str | None = None, cuisine: str | None = None, max_price: int | None = None,
        min_rating: float | None = None, max_eta: int | None = None, min_spice: int | None = None,
        max_spice: int | None = None, veg_only: bool = False, avoid_allergens: list[str] | None = None) -> Dishes:
    """Search open restaurants' dishes that are safe for this user. query matches dish or restaurant name."""
    return Dishes(dishes=core.search(uid(ctx), query, cuisine, max_price, min_rating, max_eta,
                                     min_spice, max_spice, veg_only, avoid_allergens))

@mcp.tool()
def get_menu(ctx: Context, restaurant_id: str, avoid_allergens: list[str] | None = None) -> Dishes:
    """Menu of one restaurant, limited to dishes safe for this user."""
    return Dishes(dishes=core.search(uid(ctx), restaurant_id=restaurant_id, avoid_allergens=avoid_allergens, limit=50))

@mcp.tool()
def add_to_cart(ctx: Context, dish_id: str, quantity: int = 1, replace: bool = False,
        avoid_allergens: list[str] | None = None, max_total: int | None = None) -> Cart:
    """SET a dish's quantity (0 removes). replace empties the cart first. max_total is the user's price limit."""
    return Cart(**core.add(uid(ctx), dish_id, quantity, replace, avoid_allergens, max_total))

@mcp.tool()
def view_cart(ctx: Context) -> Cart:
    """Show the cart."""
    return Cart(**core.view(uid(ctx)))

@mcp.tool()
def preview_order(ctx: Context) -> Preview:
    """Validate the cart and get a confirmation id (5 minutes). Show the preview and wait for the user's yes."""
    return Preview(**core.preview(uid(ctx)))

@mcp.tool()
def place_order(ctx: Context, confirmation_id: str) -> Placed:
    """Place the previewed order. Only after the user said yes."""
    return Placed(**core.place(uid(ctx), confirmation_id))

@mcp.tool()
def track_order(ctx: Context, order_id: str) -> Order:
    """Order status."""
    return Order(**core.track(uid(ctx), order_id))

@mcp.tool()
def cancel_order(ctx: Context, order_id: str) -> Order:
    """Cancel an order that is not yet being prepared."""
    return Order(**core.cancel(uid(ctx), order_id))

def _handle_err(e: Exception) -> JSONResponse:
    if isinstance(e, PermissionError):
        return JSONResponse({"error": str(e)}, status_code=401)
    return JSONResponse({"error": str(e)}, status_code=400)

_HANDLED = (PermissionError, ValueError, KeyError, TypeError, AttributeError) + core.IntegrityError

mcp_app = mcp.streamable_http_app()

@asynccontextmanager
async def lifespan(_app: FastAPI):
    async with mcp.session_manager.run():
        yield

app = FastAPI(title="Twiggy Genie", version="1.0.0", lifespan=lifespan)

@app.middleware("http")
async def mcp_bearer_auth(request: Request, call_next):
    if request.url.path.startswith("/mcp"):
        header = request.headers.get("authorization", "")
        if not (header.startswith("Bearer ") and core.auth(header[7:])):
            return JSONResponse({"error": "Unauthorized"}, status_code=401)
    return await call_next(request)

@app.post("/api/eval/token")
async def eval_token(request: Request):
    try: return {"token": core.make_user(await request.json())}
    except _HANDLED as e: return _handle_err(e)

@app.post("/api/signup")
async def signup(request: Request):
    try:
        b = await request.json()
        if len(b["password"]) < 8 or "@" not in b["email"]:
            raise ValueError("Valid email and 8+ character password needed")
        return {"token": core.make_user(b["profile"], b["email"], b["password"])}
    except _HANDLED as e: return _handle_err(e)

@app.post("/api/login")
async def login(request: Request):
    try:
        b = await request.json()
        return {"token": core.login(b["email"], b["password"])}
    except _HANDLED as e: return _handle_err(e)

@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "restaurants": len(core.R),
        "dishes": len(core.D),
        "database": "postgres" if core.db.is_pg else "sqlite",
        "framework": "fastapi",
        "agent": "langgraph",
    }

@app.get("/api/me")
async def me_get(request: Request):
    try:
        u = req_uid(request)
        return {**core.get_profile(u), "preferences": core.get_preferences(u)}
    except _HANDLED as e: return _handle_err(e)

@app.patch("/api/me")
async def me_patch(request: Request):
    try:
        u = req_uid(request)
        return core.update_profile(u, await request.json())
    except _HANDLED as e: return _handle_err(e)

@app.get("/api/restaurants")
async def restaurants(request: Request):
    try:
        header = request.headers.get("authorization", "")
        u = core.auth(header[7:]) if header.startswith("Bearer ") else None
        q = request.query_params
        return {"restaurants": core.list_restaurants(
            uid=u, city=q.get("city"), cuisine=q.get("cuisine"), query=q.get("query"),
            open_only=q.get("open_only") == "true",
            min_rating=float(q["min_rating"]) if q.get("min_rating") else None,
        )}
    except _HANDLED as e: return _handle_err(e)

@app.get("/api/restaurants/{restaurant_id}/menu")
async def restaurant_menu(restaurant_id: str, request: Request):
    try:
        u = req_uid(request)
        return core.get_restaurant_menu(u, restaurant_id, include_unsafe=request.query_params.get("include_unsafe") == "true")
    except _HANDLED as e: return _handle_err(e)

@app.get("/api/dishes")
async def dishes(request: Request):
    try:
        u = req_uid(request)
        q = request.query_params
        return {"dishes": core.search(
            u, query=q.get("query"), cuisine=q.get("cuisine"),
            max_price=int(q["max_price"]) if q.get("max_price") else None,
            min_rating=float(q["min_rating"]) if q.get("min_rating") else None,
            max_eta=int(q["max_eta"]) if q.get("max_eta") else None,
            min_spice=int(q["min_spice"]) if q.get("min_spice") else None,
            max_spice=int(q["max_spice"]) if q.get("max_spice") else None,
            veg_only=q.get("veg_only") == "true",
            limit=int(q.get("limit", 30)),
        )}
    except _HANDLED as e: return _handle_err(e)

@app.get("/api/cart")
async def cart_get(request: Request):
    try: return core.view(req_uid(request))
    except _HANDLED as e: return _handle_err(e)

@app.delete("/api/cart")
async def cart_delete(request: Request):
    try:
        u = req_uid(request)
        core.save(u, core.empty())
        return core.view(u)
    except _HANDLED as e: return _handle_err(e)

@app.post("/api/cart/items")
async def cart_items(request: Request):
    try:
        u = req_uid(request)
        b = await request.json()
        return core.add(u, b["dish_id"], b.get("quantity", 1), b.get("replace", False),
                        b.get("avoid_allergens"), b.get("max_total"))
    except _HANDLED as e: return _handle_err(e)

@app.post("/api/orders/preview")
async def orders_preview(request: Request):
    try: return core.preview(req_uid(request))
    except _HANDLED as e: return _handle_err(e)

@app.get("/api/orders")
async def orders_list(request: Request):
    try: return {"orders": core.list_orders(req_uid(request))}
    except _HANDLED as e: return _handle_err(e)

@app.post("/api/orders")
async def orders_place(request: Request):
    try:
        u = req_uid(request)
        b = await request.json()
        return core.place(u, b["confirmation_id"])
    except _HANDLED as e: return _handle_err(e)

@app.get("/api/orders/{order_id}")
async def order_detail(order_id: str, request: Request):
    try: return core.track(req_uid(request), order_id)
    except _HANDLED as e: return _handle_err(e)

@app.post("/api/orders/{order_id}/cancel")
async def order_cancel(order_id: str, request: Request):
    try: return core.cancel(req_uid(request), order_id)
    except _HANDLED as e: return _handle_err(e)

@app.get("/api/orders/{order_id}/stream")
async def order_stream(order_id: str, request: Request):
    token = request.query_params.get("token") or request.headers.get("authorization", "").removeprefix("Bearer ")
    u = core.auth(token)
    if not u: return JSONResponse({"error": "Unauthorized"}, status_code=401)

    async def gen():
        last = None
        for _ in range(120):
            try:
                st = core.track(u, order_id)
            except ValueError as e:
                yield f"data: {json.dumps({'error': str(e)})}\n\n"
                break
            if st["status"] != last:
                last = st["status"]
                yield f"data: {json.dumps(st)}\n\n"
            if st["status"] in ("DELIVERED", "CANCELLED"):
                break
            await asyncio.sleep(2)

    return StreamingResponse(gen(), media_type="text/event-stream")

@app.post("/api/chat")
async def chat_endpoint(request: Request):
    try:
        u = req_uid(request)
        b = await request.json()
    except _HANDLED as e:
        return _handle_err(e)

    messages = b.get("messages", [])
    llm_overrides = b.get("llm") or {}

    async def gen():
        async for ev in agent.stream_chat(u, messages, llm_overrides=llm_overrides):
            yield f"data: {json.dumps(ev)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")

@app.get("/", response_class=HTMLResponse)
async def index():
    html_file = STATIC / "index.html"
    if html_file.exists():
        return HTMLResponse(html_file.read_text())
    return HTMLResponse("<h1>Twiggy Genie API</h1><p>Static UI not found.</p>")

# Mount official MCP Streamable HTTP app last so /mcp is served directly
app.mount("/", mcp_app)
