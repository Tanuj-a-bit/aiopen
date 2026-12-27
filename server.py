"""Twiggy Genie FastAPI backend + Streamable HTTP MCP server (/mcp) + Google OIDC."""
import asyncio, json, logging, os, secrets
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from mcp.server.fastmcp import Context, FastMCP
from pydantic import BaseModel, Field
import agent, auth_oidc, core

STATIC = Path(__file__).parent / "static"
SESSION_COOKIE = "twiggy_session"
CSRF_COOKIE = "twiggy_csrf"
FRONTEND_URL = os.getenv("FRONTEND_URL", "https://aiopen-mu.vercel.app").rstrip("/")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "1") != "0"

# Maps session_id hash -> ephemeral MCP bearer token for same-origin Genie tool calls
_SESSION_MCP_TOKENS: dict[str, str] = {}

class Dish(BaseModel):
    dish_id: str; name: str; restaurant_id: str; restaurant: str; cuisine: str; price: int
    spice_level: int; allergens: list[str]; rating: float; eta_minutes: int
    prep_minutes: int | None = None; travel_minutes: int | None = None
    reason: str | None = None
class Dishes(BaseModel):
    dishes: list[Dish]
    relax_suggestions: list[str] = []
class Line(Dish):
    quantity: int
class Cart(BaseModel):
    items: list[Line]; total: int; max_total: int | None; avoiding: list[str]; over_budget: bool; eta_minutes: int
class CheckResult(BaseModel):
    passed: bool; reason: str
class Preview(Cart):
    confirmation_id: str; needs_second_confirmation: bool
    subtotal: int | None = None; delivery_fee: int = 0; platform_fee: int = 0
    delivery_address: str | None = None; expires_at: str | None = None
    expires_in_seconds: int = 300; budget_warning: str | None = None
    cart_hash: str | None = None; checks: dict[str, CheckResult] | None = None; all_passed: bool = True
class Placed(BaseModel):
    status: str; total: int; message: str; order_id: str | None = None; confirmation_id: str | None = None; approval_url: str | None = None
class Order(BaseModel):
    order_id: str; status: str; total: int

mcp = FastMCP("twiggy", host="0.0.0.0", stateless_http=True, json_response=True, instructions=
    "Food ordering. Pass the user's stated allergies and price limit to add_to_cart. Ask one question if the request "
    "is vague. Show preview_order to the user and wait for an explicit yes before place_order.")

def uid(ctx: Context) -> int:
    header = ctx.request_context.request.headers.get("authorization", "")
    if not header.startswith("Bearer "):
        raise ValueError("Unauthorized")
    user = core.auth(header[7:])
    if not user: raise ValueError("Unauthorized")
    return user

def _is_https(request: Request) -> bool:
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    return proto == "https"

def _set_session_cookies(response, request: Request, sid: str, csrf: str):
    secure = COOKIE_SECURE and _is_https(request)
    response.set_cookie(
        SESSION_COOKIE, sid, httponly=True, secure=secure, samesite="lax", max_age=7 * 86400, path="/"
    )
    response.set_cookie(
        CSRF_COOKIE, csrf, httponly=False, secure=secure, samesite="lax", max_age=7 * 86400, path="/"
    )

def req_uid(request: Request, check_csrf: bool = False) -> int:
    header = request.headers.get("authorization", "")
    if header.startswith("Bearer "):
        user = core.auth(header[7:])
        if not user:
            raise PermissionError("Unauthorized")
        return user
    sid = request.cookies.get(SESSION_COOKIE)
    sess = core.get_session(sid) if sid else None
    if not sess:
        raise PermissionError("Unauthorized")
    if check_csrf and request.method in ("POST", "PATCH", "PUT", "DELETE"):
        csrf_hdr = request.headers.get("x-csrf-token", "")
        if not csrf_hdr or not secrets.compare_digest(csrf_hdr, sess["csrf_token"]):
            raise PermissionError("Invalid CSRF token")
    return sess["user_id"]

def _client_ip(request: Request) -> str:
    # Never trust client-supplied X-Forwarded-For; use the actual peer socket address
    return request.client.host if request.client else "unknown"

def _rate_key(prefix: str, request: Request, body: dict | None = None) -> str:
    email = str((body or {}).get("email") or "").strip().lower()
    ip = _client_ip(request)
    return f"{prefix}:{ip}:{email}" if email else f"{prefix}:{ip}"

def _merge_allergens(a: list[str] | None, b: list[str] | None) -> list[str] | None:
    merged = [*(a or []), *(b or [])]
    return merged or None

@mcp.tool()
def search_restaurants(ctx: Context, query: str | None = None, cuisine: str | None = None, max_price: int | None = None,
        min_rating: float | None = None, max_eta: int | None = None, min_spice: int | None = None,
        max_spice: int | None = None, veg_only: bool = False, avoid_allergens: list[str] | None = None,
        exclude_allergens: list[str] | None = None, exclude_names: list[str] | None = None) -> Dishes:
    """Search open restaurants' dishes that are safe for this user. query matches dish or restaurant name.
    exclude_names skips dishes (all sizes) the user has already seen or does not want."""
    return Dishes(**core.search_detailed(uid(ctx), query, cuisine, max_price, min_rating, max_eta,
                                          min_spice, max_spice, veg_only,
                                          _merge_allergens(avoid_allergens, exclude_allergens),
                                          exclude_names=exclude_names))

@mcp.tool()
def get_menu(ctx: Context, restaurant_id: str, avoid_allergens: list[str] | None = None,
             exclude_allergens: list[str] | None = None) -> Dishes:
    """Menu of one restaurant, limited to dishes safe for this user."""
    u = uid(ctx)
    if restaurant_id not in core.R:
        raise core.TwiggyError("UNKNOWN_RESTAURANT", f"Unknown restaurant '{restaurant_id}'", "Use search_restaurants to find open restaurants")
    r = core.R[restaurant_id]
    p, _ = core.load(u)
    if r["city"] != p["city"]:
        raise core.TwiggyError("CITY_MISMATCH", f"{r['name']} is in {r['city']} and does not deliver to your city ({p['city']})", "Search for open restaurants in your city")
    if not core.is_open(r):
        raise core.TwiggyError("RESTAURANT_CLOSED", f"{r['name']} is closed (open hours: {r['open_hours']})", "Search for open restaurants")
    return Dishes(dishes=core.search(u, restaurant_id=restaurant_id,
                                     avoid_allergens=_merge_allergens(avoid_allergens, exclude_allergens), limit=50))

@mcp.tool()
def add_to_cart(ctx: Context, dish_id: str, quantity: int = 1, replace: bool = False,
        avoid_allergens: list[str] | None = None, exclude_allergens: list[str] | None = None,
        max_total: int | None = None) -> Cart:
    """SET a dish's quantity (0 removes). replace empties the cart first. max_total is the user's price limit."""
    return Cart(**core.add(uid(ctx), dish_id, quantity, replace,
                           _merge_allergens(avoid_allergens, exclude_allergens), max_total))

@mcp.tool()
def view_cart(ctx: Context) -> Cart:
    """Show the cart."""
    return Cart(**core.view(uid(ctx)))

@mcp.tool()
def preview_order(ctx: Context) -> Preview:
    """Validate the cart and get a confirmation id (5 minutes). Show the preview and wait for the user's yes."""
    return Preview(**core.preview(uid(ctx)))

@mcp.tool()
async def place_order(ctx: Context, confirmation_id: str) -> Placed:
    """Place the previewed order. Only after the user said yes."""
    u = uid(ctx)
    from mcp.types import ClientCapabilities, ElicitationCapability
    if ctx.session.check_client_capability(ClientCapabilities(elicitation=ElicitationCapability())):
        class _ApproveOrder(BaseModel):
            confirm: bool = Field(description="Confirm placing this food order")
        elicit = await ctx.elicit(
            message=f"Approve placing your order (confirmation {confirmation_id})?",
            schema=_ApproveOrder,
        )
        if elicit.action != "accept" or not getattr(elicit.data, "confirm", False):
            raise core.TwiggyError(
                "APPROVAL_DECLINED",
                "Order was not approved by the user.",
                "Ask the user to confirm before calling place_order",
            )
    return Placed(**core.place(u, confirmation_id))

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
        return JSONResponse({"error": str(e), "code": "UNAUTHORIZED", "message": str(e), "next_step": "Sign in or pass a valid Bearer token"}, status_code=401)
    if isinstance(e, core.TwiggyError):
        body = {"error": str(e), "code": e.code, "message": e.message, "next_step": e.next_step}
        if e.checks is not None:
            body["checks"] = e.checks
        return JSONResponse(body, status_code=400)
    return JSONResponse({"error": str(e), "code": "BAD_REQUEST", "message": str(e), "next_step": "Check your inputs and try again"}, status_code=400)

_HANDLED = (PermissionError, ValueError, KeyError, TypeError, AttributeError) + core.IntegrityError

mcp_app = mcp.streamable_http_app()

@asynccontextmanager
async def lifespan(_app: FastAPI):
    async with mcp.session_manager.run():
        yield

app = FastAPI(title="Twiggy Genie", version="2.0.0", lifespan=lifespan)

@app.exception_handler(Exception)
async def _unhandled_exception_handler(_request: Request, _exc: Exception):
    return JSONResponse(
        {"error": "Internal server error", "code": "INTERNAL_ERROR", "message": "Something went wrong on the server", "next_step": "Please try again shortly"},
        status_code=500,
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_URL, "https://aiopen-mu.vercel.app", "https://aiopen-gwnx.onrender.com"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def security_and_mcp_auth(request: Request, call_next):
    if request.url.path.startswith("/mcp"):
        header = request.headers.get("authorization", "")
        if not (header.startswith("Bearer ") and core.auth(header[7:])):
            return JSONResponse({"error": "Unauthorized"}, status_code=401)
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "geolocation=(self), camera=(), microphone=(self)")
    if _is_https(request):
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response

_eval_limiter = auth_oidc.RateLimiter(max_requests=300, window_seconds=60)
_demo_limiter = auth_oidc.RateLimiter(max_requests=30, window_seconds=60)


@app.post("/api/eval/token")
async def eval_token(request: Request):
    try:
        if not _eval_limiter.check(_rate_key("eval", request)):
            return JSONResponse({"error": "Too many token requests. Please wait a minute."}, status_code=429)
        return {"token": core.make_user(await request.json())}
    except _HANDLED as e:
        return _handle_err(e)

@app.post("/api/signup/send-otp")
async def signup_send_otp(request: Request):
    try:
        b = await request.json()
        if not auth_oidc.auth_limiter.check(_rate_key("otp", request, b)):
            return JSONResponse({"error": "Too many OTP requests. Please wait a minute."}, status_code=429)
        return core.request_signup_otp(b["email"], b["password"], b["profile"])
    except _HANDLED as e:
        return _handle_err(e)

@app.post("/api/signup/verify-otp")
async def signup_verify_otp(request: Request):
    try:
        b = await request.json()
        if not auth_oidc.auth_limiter.check(_rate_key("verify", request, b)):
            return JSONResponse({"error": "Too many verification attempts. Please wait a minute."}, status_code=429)
        token = core.verify_signup_otp(b["email"], b["otp"])
        u = core.auth(token)
        sid, csrf, _ = core.create_session(u)
        _SESSION_MCP_TOKENS[core.sha(sid)] = token
        resp = JSONResponse({"token": token, "csrf_token": csrf, "user": core.get_profile(u)})
        _set_session_cookies(resp, request, sid, csrf)
        return resp
    except _HANDLED as e:
        return _handle_err(e)

@app.post("/api/login")
async def login(request: Request):
    try:
        b = await request.json()
        if not auth_oidc.auth_limiter.check(_rate_key("login", request, b)):
            return JSONResponse({"error": "Too many login attempts. Please wait a minute."}, status_code=429)
        token = core.login(b["email"], b["password"])
        u = core.auth(token)
        sid, csrf, _ = core.create_session(u)
        _SESSION_MCP_TOKENS[core.sha(sid)] = token
        resp = JSONResponse({"token": token, "csrf_token": csrf, "user": core.get_profile(u)})
        _set_session_cookies(resp, request, sid, csrf)
        return resp
    except _HANDLED as e:
        return _handle_err(e)

@app.post("/api/auth/demo")
async def demo_login(request: Request):
    if not _demo_limiter.check(_rate_key("demo", request)):
        return JSONResponse({"error": "Too many demo login requests. Please wait a minute."}, status_code=429)
    token = core.make_user({"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500})
    u = core.auth(token)
    sid, csrf, _ = core.create_session(u)
    _SESSION_MCP_TOKENS[core.sha(sid)] = token
    resp = JSONResponse({"token": token, "csrf_token": csrf, "user": core.get_profile(u)})
    _set_session_cookies(resp, request, sid, csrf)
    return resp

@app.post("/api/auth/logout")
async def logout(request: Request):
    sid = request.cookies.get(SESSION_COOKIE)
    if sid:
        core.delete_session(sid)
        _SESSION_MCP_TOKENS.pop(core.sha(sid), None)
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(SESSION_COOKIE, path="/")
    resp.delete_cookie(CSRF_COOKIE, path="/")
    return resp

@app.post("/api/auth/forgot-password/send-otp")
async def forgot_send_otp(request: Request):
    try:
        b = await request.json()
        if not auth_oidc.auth_limiter.check(_rate_key("forgot_otp", request, b)):
            return JSONResponse({"error": "Too many OTP requests. Please wait a minute."}, status_code=429)
        return core.request_password_reset_otp(b["email"])
    except _HANDLED as e:
        return _handle_err(e)

@app.post("/api/auth/forgot-password/reset")
async def forgot_reset_password(request: Request):
    try:
        b = await request.json()
        if not auth_oidc.auth_limiter.check(_rate_key("forgot_reset", request, b)):
            return JSONResponse({"error": "Too many reset attempts. Please wait a minute."}, status_code=429)
        token = core.verify_password_reset_otp(b["email"], b["otp"], b["password"])
        u = core.auth(token)
        sid, csrf, _ = core.create_session(u)
        _SESSION_MCP_TOKENS[core.sha(sid)] = token
        resp = JSONResponse({"token": token, "csrf_token": csrf, "user": core.get_profile(u)})
        _set_session_cookies(resp, request, sid, csrf)
        return resp
    except _HANDLED as e:
        return _handle_err(e)

@app.post("/api/auth/mcp-token")
async def new_mcp_token(request: Request):
    try:
        u = req_uid(request, check_csrf=True)
        tok = core.rotate_mcp_token(u)
        sid = request.cookies.get(SESSION_COOKIE)
        if sid:
            _SESSION_MCP_TOKENS[core.sha(sid)] = tok
        return {"token": tok}
    except _HANDLED as e:
        return _handle_err(e)

@app.get("/api/auth/google/start")
async def google_start(request: Request):
    if not auth_oidc.auth_limiter.check(f"gstart:{_client_ip(request)}"):
        return JSONResponse({"error": "Too many attempts."}, status_code=429)
    client_id = os.getenv("GOOGLE_CLIENT_ID", "")
    if not client_id:
        return JSONResponse({"error": "Google Sign-In is not configured (set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)."}, status_code=501)
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "https://aiopen-gwnx.onrender.com/api/auth/google/callback")
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier, challenge = auth_oidc.pkce_pair()
    core.create_oauth_state(state, nonce, verifier)
    url = auth_oidc.build_google_auth_url(client_id, redirect_uri, state, nonce, challenge)
    return RedirectResponse(url)

@app.get("/api/auth/google/callback", name="google_callback")
async def google_callback(request: Request, code: str = "", state: str = "", error: str = ""):
    if not auth_oidc.auth_limiter.check(f"gcb:{_client_ip(request)}"):
        return JSONResponse({"error": "Too many attempts."}, status_code=429)
    if error or not code or not state:
        return RedirectResponse(f"{FRONTEND_URL}/login?error=google_cancelled")
    saved = core.consume_oauth_state(state)
    if not saved:
        return JSONResponse({"error": "Invalid or expired OAuth state"}, status_code=400)
    try:
        redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "https://aiopen-gwnx.onrender.com/api/auth/google/callback")
        tokens = await auth_oidc.exchange_code_for_tokens(code, saved["code_verifier"], redirect_uri)
        id_token = tokens.get("id_token", "")
        jwks = await auth_oidc.fetch_google_jwks()
        claims = auth_oidc.verify_id_token(id_token, jwks, os.getenv("GOOGLE_CLIENT_ID", ""), saved["nonce"])
        u, needs_onboarding = core.find_or_create_google_user(claims["sub"], claims.get("email"))
        # Issue a 60s single-use exchange code so the frontend origin sets the HttpOnly session cookie
        ex_code = secrets.token_urlsafe(32)
        core.create_oauth_state(f"ex:{ex_code}", str(u), "1" if needs_onboarding else "0", ttl_seconds=60)
        return RedirectResponse(f"{FRONTEND_URL}/login?exchange={ex_code}")
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)

@app.post("/api/auth/exchange")
async def exchange_session(request: Request):
    try:
        b = await request.json()
        code = str(b.get("code", "")).strip()
        saved = core.consume_oauth_state(f"ex:{code}") if code else None
        if not saved:
            raise ValueError("Invalid or expired login exchange code")
        u = int(saved["nonce"])
        needs_onboarding = saved["code_verifier"] == "1"
        sid, csrf, _ = core.create_session(u)
        _SESSION_MCP_TOKENS[core.sha(sid)] = core.issue_token(u, kind="session")
        resp = JSONResponse({"ok": True, "onboarding": needs_onboarding, "csrf_token": csrf})
        _set_session_cookies(resp, request, sid, csrf)
        return resp
    except _HANDLED as e:
        return _handle_err(e)

@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "restaurants": len(core.R),
        "dishes": len(core.D),
        "database": core.db.backend,
        "framework": "fastapi",
        "agent": "langgraph",
        "google_auth_configured": bool(os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET")),
    }

@app.get("/api/me")
async def me_get(request: Request):
    try:
        u = req_uid(request)
        return {**core.get_profile(u), "preferences": core.get_preferences(u)}
    except _HANDLED as e:
        return _handle_err(e)

@app.patch("/api/me")
async def me_patch(request: Request):
    try:
        u = req_uid(request, check_csrf=True)
        return core.update_profile(u, await request.json())
    except _HANDLED as e:
        return _handle_err(e)

@app.get("/api/restaurants")
async def restaurants(request: Request):
    try:
        u = None
        try:
            u = req_uid(request)
        except PermissionError:
            u = None
        q = request.query_params
        return {
            "restaurants": core.list_restaurants(
                uid=u, city=q.get("city"), cuisine=q.get("cuisine"), query=q.get("query"),
                open_only=q.get("open_only") == "true",
                min_rating=float(q["min_rating"]) if q.get("min_rating") else None,
                max_eta=int(q["max_eta"]) if q.get("max_eta") else None,
                max_price=int(q["max_price"]) if q.get("max_price") else None,
                veg_only=q.get("veg_only") == "true",
                user_city=q.get("user_city"),
                lat=float(q["lat"]) if q.get("lat") else None,
                lng=float(q["lng"]) if q.get("lng") else None,
            ),
            "cuisines": sorted({r["cuisine"] for r in core.R.values()}),
            "total": len(core.R),
        }
    except _HANDLED as e:
        return _handle_err(e)

@app.get("/api/restaurants/{restaurant_id}/menu")
async def restaurant_menu(restaurant_id: str, request: Request):
    try:
        u = req_uid(request)
        q = request.query_params
        return core.get_restaurant_menu(
            u, restaurant_id,
            include_unsafe=q.get("include_unsafe") == "true",
            lat=float(q["lat"]) if q.get("lat") else None,
            lng=float(q["lng"]) if q.get("lng") else None,
            sort_by=q.get("sort_by", "eta_rating"),
        )
    except _HANDLED as e:
        return _handle_err(e)

@app.get("/api/suggestions")
async def suggestions(request: Request):
    u = None
    try:
        u = req_uid(request)
    except PermissionError:
        u = None
    city = request.query_params.get("city")
    return core.suggest_now(u, city=city)


@app.post("/api/group-orders")
async def create_group(request: Request):
    try:
        u = req_uid(request, check_csrf=True)
        b = await request.json()
        res = core.create_group_order(u, b["restaurant_id"], int(b.get("expires_in", 3600)))
        return {**res, "share_path": f"/group/{res['group_id']}"}
    except _HANDLED as e:
        return _handle_err(e)


@app.get("/api/group-orders/{gid}")
async def get_group(gid: str, request: Request):
    u = None
    try:
        u = req_uid(request)
    except PermissionError:
        u = None
    try:
        return core.get_group_order(gid, caller_uid=u)
    except _HANDLED as e:
        return _handle_err(e)


@app.post("/api/group-orders/{gid}/items")
async def add_group_item_route(gid: str, request: Request):
    try:
        b = await request.json()
        return core.add_group_item(
            gid,
            member_name=b.get("member_name", ""),
            diet=b.get("diet", "nonveg"),
            member_allergens=b.get("allergens") or [],
            dish_id=b["dish_id"],
            quantity=b.get("quantity", 1),
        )
    except _HANDLED as e:
        return _handle_err(e)


@app.post("/api/group-orders/{gid}/preview")
async def preview_group_route(gid: str, request: Request):
    try:
        u = req_uid(request, check_csrf=True)
        return core.preview_group_order(u, gid)
    except _HANDLED as e:
        return _handle_err(e)


@app.post("/api/group-orders/{gid}/place")
async def place_group_route(gid: str, request: Request):
    try:
        u = req_uid(request, check_csrf=True)
        b = await request.json()
        return core.place_group_order(u, gid, b.get("confirmation_id", ""))
    except _HANDLED as e:
        return _handle_err(e)


@app.get("/api/dishes")
async def dishes(request: Request):
    try:
        u = None
        try:
            u = req_uid(request)
        except PermissionError:
            u = None
        q = request.query_params
        if q.get("all") == "true" or u is None:
            return core.list_all_dishes(
                uid=u,
                city=q.get("city"),
                cuisine=q.get("cuisine"),
                query=q.get("query"),
                open_only=q.get("open_only") == "true",
                veg_only=q.get("veg_only") == "true",
                max_price=int(q["max_price"]) if q.get("max_price") else None,
                min_rating=float(q["min_rating"]) if q.get("min_rating") else None,
                max_eta=int(q["max_eta"]) if q.get("max_eta") else None,
                user_city=q.get("user_city"),
                lat=float(q["lat"]) if q.get("lat") else None,
                lng=float(q["lng"]) if q.get("lng") else None,
                offset=int(q.get("offset", 0)),
                limit=int(q.get("limit", 24)),
                sort_by=q.get("sort_by", "eta_rating"),
            )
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
    except _HANDLED as e:
        return _handle_err(e)

@app.get("/api/cart")
async def cart_get(request: Request):
    try:
        return core.view(req_uid(request))
    except _HANDLED as e:
        return _handle_err(e)

@app.delete("/api/cart")
async def cart_delete(request: Request):
    try:
        u = req_uid(request, check_csrf=True)
        core.save(u, core.empty())
        core.clear_confirmations(u)
        return core.view(u)
    except _HANDLED as e:
        return _handle_err(e)

@app.post("/api/cart/items")
async def cart_items(request: Request):
    try:
        u = req_uid(request, check_csrf=True)
        b = await request.json()
        return core.add(u, b["dish_id"], b.get("quantity", 1), b.get("replace", False),
                        b.get("avoid_allergens"), b.get("max_total"))
    except _HANDLED as e:
        return _handle_err(e)

@app.post("/api/orders/preview")
async def orders_preview(request: Request):
    try:
        return core.preview(req_uid(request, check_csrf=True))
    except _HANDLED as e:
        return _handle_err(e)

@app.get("/api/orders")
async def orders_list(request: Request):
    try:
        return {"orders": core.list_orders(req_uid(request))}
    except _HANDLED as e:
        return _handle_err(e)

@app.post("/api/orders")
async def orders_place(request: Request):
    try:
        u = req_uid(request, check_csrf=True)
        b = await request.json()
        return core.place(u, b["confirmation_id"])
    except _HANDLED as e:
        return _handle_err(e)

@app.post("/api/orders/approve-high-value")
async def orders_approve_high_value(request: Request):
    try:
        # Must be a signed-in browser session with CSRF (never a raw Bearer token)
        sid = request.cookies.get(SESSION_COOKIE)
        sess = core.get_session(sid) if sid else None
        if not sess:
            raise PermissionError("Web session required to approve high-value orders")
        csrf_hdr = request.headers.get("x-csrf-token", "")
        if not csrf_hdr or not secrets.compare_digest(csrf_hdr, sess["csrf_token"]):
            raise PermissionError("Invalid CSRF token")
        b = await request.json()
        return core.approve_high_value(sess["user_id"], b.get("confirmation_id", ""))
    except _HANDLED as e:
        return _handle_err(e)

@app.get("/api/orders/{order_id}")
async def order_detail(order_id: str, request: Request):
    try:
        return core.track(req_uid(request), order_id)
    except _HANDLED as e:
        return _handle_err(e)

@app.post("/api/orders/{order_id}/cancel")
async def order_cancel(order_id: str, request: Request):
    try:
        return core.cancel(req_uid(request, check_csrf=True), order_id)
    except _HANDLED as e:
        return _handle_err(e)

@app.get("/api/orders/{order_id}/stream")
async def order_stream(order_id: str, request: Request):
    token = request.query_params.get("token") or request.headers.get("authorization", "").removeprefix("Bearer ")
    u = core.auth(token) if token else None
    if not u:
        sid = request.cookies.get(SESSION_COOKIE)
        sess = core.get_session(sid) if sid else None
        u = sess["user_id"] if sess else None
    if not u:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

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

def _mcp_self_url() -> str:
    return os.getenv("MCP_SELF_URL") or f"http://localhost:{os.getenv('PORT', '8000')}/mcp"


@app.post("/api/chat")
async def chat_endpoint(request: Request):
    try:
        u = req_uid(request, check_csrf=True)
        b = await request.json()
    except _HANDLED as e:
        return _handle_err(e)

    messages = b.get("messages", [])
    llm_overrides = b.get("llm") or {}
    sid = request.cookies.get(SESSION_COOKIE)
    chat_id = str(b.get("chat_id") or "").strip() or (f"sess:{core.sha(sid)}" if sid else f"req:{secrets.token_urlsafe(8)}")

    # Resolve Bearer token to route Genie's tool calls through our own /mcp endpoint
    auth_hdr = request.headers.get("authorization", "")
    bearer = auth_hdr[7:] if auth_hdr.startswith("Bearer ") else None
    if not bearer:
        if sid:
            sid_hash = core.sha(sid)
            bearer = _SESSION_MCP_TOKENS.get(sid_hash)
            if not bearer:
                bearer = core.issue_token(u, kind="session", ttl_seconds=3600)
                _SESSION_MCP_TOKENS[sid_hash] = bearer

    mcp_url = _mcp_self_url()
    executor = None
    mcp_err = None
    if bearer:
        mcp_exe = agent.MCPToolExecutor(mcp_url, bearer)
        if await mcp_exe.ping():
            executor = mcp_exe
        else:
            mcp_err = f"Could not connect to MCP server at {mcp_url}."
            logging.error("Genie /mcp ping failed (%s) for user %s", mcp_url, u)
    else:
        mcp_err = "Missing MCP bearer token for /api/chat."
        logging.error("Genie /mcp missing bearer token for user %s", u)

    async def gen():
        if mcp_err or executor is None:
            yield f"data: {json.dumps({'type': 'mcp_status', 'connected': False})}\n\n"
            yield f"data: {json.dumps({'type': 'error', 'code': 'MCP_UNAVAILABLE', 'error': mcp_err or 'MCP server unavailable.'})}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'tool_calls': 0, 'latency_ms': 0, 'model': 'none', 'mcp_connected': False})}\n\n"
            return
        yield f"data: {json.dumps({'type': 'mcp_status', 'connected': True})}\n\n"
        has_web_session = bool(sid and core.get_session(sid))
        async for ev in agent.stream_chat(u, messages, llm_overrides=llm_overrides, executor=executor, chat_id=chat_id, web_session_verified=has_web_session):
            yield f"data: {json.dumps(ev)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")

@app.get("/")
async def index():
    return RedirectResponse(FRONTEND_URL, status_code=307)

# Mount official MCP Streamable HTTP app last so /mcp is served directly
app.mount("/", mcp_app)
