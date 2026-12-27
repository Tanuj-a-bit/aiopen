"""Business rules. Every guardrail lives here, so the MCP server, REST and agent share it."""
import re
import hashlib, json, math, os, secrets, smtplib, sqlite3, threading, time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

try:
    import psycopg2
except ImportError:
    psycopg2 = None
try:
    import httpx
except ImportError:
    httpx = None

DATA = Path(__file__).parent / "data"
R = {r["id"]: r for r in json.loads((DATA / "restaurants.json").read_text())}
D = {d["id"]: d for d in json.loads((DATA / "dishes.json").read_text())}
AVG_PREP = {
    rid: round(sum(preps) / len(preps))
    for rid in R
    if (preps := [d["prep_minutes"] for d in D.values() if d["restaurant_id"] == rid])
}
ALLERGENS = {a for d in D.values() for a in d["allergens"]}
ALIASES = {"peanuts": ["peanut"], "nut": ["peanut", "tree_nut"], "nuts": ["peanut", "tree_nut"], "tree nuts": ["tree_nut"], "tree_nuts": ["tree_nut"],
           "milk": ["dairy"], "lactose": ["dairy"], "doodh": ["dairy"], "eggs": ["egg"], "anda": ["egg"], "ande": ["egg"],
           "wheat": ["gluten"], "soya": ["soy"], "mungfali": ["peanut"], "cashew": ["tree_nut"], "cashews": ["tree_nut"], "kaju": ["tree_nut"],
           "almond": ["tree_nut"], "almonds": ["tree_nut"], "badam": ["tree_nut"], "walnut": ["tree_nut"], "walnuts": ["tree_nut"], "moongfali": ["peanut"],
           "prawn": ["shellfish"], "prawns": ["shellfish"], "shellfishes": ["shellfish"]}
DIETS = {"veg": {"veg"}, "jain": {"veg"}, "eggetarian": {"veg", "egg"}, "nonveg": {"veg", "egg", "nonveg"}}

IntegrityError = (sqlite3.IntegrityError,) + ((psycopg2.IntegrityError,) if psycopg2 else ())

class _Rows:
    def __init__(self, rows):
        self._rows = rows
    def fetchone(self):
        return self._rows[0] if self._rows else None
    def fetchall(self):
        return list(self._rows)

def _load_dotenv():
    env_file = Path(__file__).parent / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

_load_dotenv()

class _DB:
    """Thin DB adapter: Postgres (DATABASE_URL) or Supabase REST (SUPABASE_URL + SUPABASE_SECRET_KEY). SQLite only for :memory: tests."""
    def __init__(self):
        self._lock = threading.RLock()
        self.url = os.getenv("DATABASE_URL", "")
        self.sb_url = os.getenv("SUPABASE_URL", "").rstrip("/")
        self.sb_key = os.getenv("SUPABASE_SECRET_KEY", "")
        db_path = os.getenv("DB_PATH", "")
        self.is_pg = bool(db_path != ":memory:" and self.url.startswith(("postgres://", "postgresql://")) and psycopg2)
        self.is_supabase = bool(not self.is_pg and db_path != ":memory:" and self.sb_url and self.sb_key and httpx)
        self.backend = "postgres" if self.is_pg else "supabase" if self.is_supabase else "sqlite"
        if self.is_pg:
            dsn = self.url.replace("postgres://", "postgresql://", 1)
            self.conn = psycopg2.connect(dsn)
            self._init_pg()
        elif self.is_supabase:
            self.conn = None
            self.http = httpx.Client(
                base_url=f"{self.sb_url}/rest/v1",
                headers={"apikey": self.sb_key, "Authorization": f"Bearer {self.sb_key}", "Content-Type": "application/json"},
                timeout=15.0,
            )
        elif db_path == ":memory:":
            self.conn = sqlite3.connect(":memory:", check_same_thread=False)
            self._init_sqlite()
        elif os.getenv("LOCAL_SQLITE") == "1":
            sqlite_path = db_path or str(Path(__file__).parent / "twiggy.db")
            self.conn = sqlite3.connect(sqlite_path, check_same_thread=False)
            self._init_sqlite()
        else:
            raise RuntimeError(
                "No remote database configured. Set SUPABASE_URL + SUPABASE_SECRET_KEY (or DATABASE_URL), "
                "or set LOCAL_SQLITE=1 for local SQLite development."
            )

    def _init_sqlite(self):
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE, password TEXT, token TEXT UNIQUE,
          token_expires REAL, google_sub TEXT UNIQUE, onboarding_complete INTEGER DEFAULT 1, profile TEXT, cart TEXT);
        CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, user_id INTEGER, csrf_token TEXT, expires REAL);
        CREATE TABLE IF NOT EXISTS oauth_states(state TEXT PRIMARY KEY, nonce TEXT, code_verifier TEXT, expires REAL);
        CREATE TABLE IF NOT EXISTS email_otps(email TEXT PRIMARY KEY, otp_hash TEXT, payload TEXT, attempts INTEGER DEFAULT 0, expires REAL);
        CREATE TABLE IF NOT EXISTS confirmations(id TEXT PRIMARY KEY, user_id INTEGER, snapshot TEXT, chat_id TEXT, expires REAL);
        CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, user_id INTEGER, body TEXT, placed REAL, cancelled INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS mcp_tokens(token_hash TEXT PRIMARY KEY, user_id INTEGER, kind TEXT DEFAULT 'session', expires REAL);
        CREATE TABLE IF NOT EXISTS group_orders(id TEXT PRIMARY KEY, host_user_id INTEGER, restaurant_id TEXT, items TEXT, expires REAL, closed INTEGER DEFAULT 0);
        """)

    def _init_pg(self):
        with self.conn:
            with self.conn.cursor() as cur:
                cur.execute("""
                CREATE TABLE IF NOT EXISTS users(id SERIAL PRIMARY KEY, email TEXT UNIQUE, password TEXT, token TEXT UNIQUE,
                  token_expires DOUBLE PRECISION, google_sub TEXT UNIQUE, onboarding_complete INTEGER DEFAULT 1, profile TEXT, cart TEXT);
                CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, user_id INTEGER, csrf_token TEXT, expires DOUBLE PRECISION);
                CREATE TABLE IF NOT EXISTS oauth_states(state TEXT PRIMARY KEY, nonce TEXT, code_verifier TEXT, expires DOUBLE PRECISION);
                CREATE TABLE IF NOT EXISTS email_otps(email TEXT PRIMARY KEY, otp_hash TEXT, payload TEXT, attempts INTEGER DEFAULT 0, expires DOUBLE PRECISION);
                CREATE TABLE IF NOT EXISTS confirmations(id TEXT PRIMARY KEY, user_id INTEGER, snapshot TEXT, chat_id TEXT, expires DOUBLE PRECISION);
                CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, user_id INTEGER, body TEXT, placed DOUBLE PRECISION, cancelled INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS mcp_tokens(token_hash TEXT PRIMARY KEY, user_id INTEGER, kind TEXT DEFAULT 'session', expires DOUBLE PRECISION);
                CREATE TABLE IF NOT EXISTS group_orders(id TEXT PRIMARY KEY, host_user_id INTEGER, restaurant_id TEXT, items TEXT, expires DOUBLE PRECISION, closed INTEGER DEFAULT 0);
                """)

    def _sb_exec(self, sql, params):
        s = " ".join(sql.split())
        if s == "INSERT INTO users(email,password,token,token_expires,profile,cart) VALUES(?,?,?,?,?,?)":
            email, password, token, token_expires, profile, cart = params
            r = self.http.post("/users", json={"email": email, "password": password, "token": token,
                                               "token_expires": token_expires, "profile": profile, "cart": cart})
            if r.status_code == 400 and "token_expires" in r.text:
                r = self.http.post("/users", json={"email": email, "password": password, "token": token, "profile": profile, "cart": cart})
            if r.status_code == 409:
                raise sqlite3.IntegrityError(r.text)
            r.raise_for_status()
            return _Rows([])
        if s == "SELECT id,password FROM users WHERE email=?":
            r = self.http.get("/users", params={"select": "id,password", "email": f"eq.{params[0]}", "limit": 1})
            r.raise_for_status()
            return _Rows([(x["id"], x["password"]) for x in r.json()])
        if s == "UPDATE users SET token=?,token_expires=? WHERE id=?":
            r = self.http.patch("/users", params={"id": f"eq.{params[2]}"}, json={"token": params[0], "token_expires": params[1]})
            if r.status_code == 400 and "token_expires" in r.text:
                r = self.http.patch("/users", params={"id": f"eq.{params[2]}"}, json={"token": params[0]})
            r.raise_for_status()
            return _Rows([])
        if s == "SELECT id,token_expires FROM users WHERE token=?":
            r = self.http.get("/users", params={"select": "id,token_expires", "token": f"eq.{params[0]}", "limit": 1})
            if r.status_code == 400 and "token_expires" in r.text:
                r = self.http.get("/users", params={"select": "id", "token": f"eq.{params[0]}", "limit": 1})
                r.raise_for_status()
                return _Rows([(x["id"], None) for x in r.json()])
            r.raise_for_status()
            return _Rows([(x["id"], x.get("token_expires")) for x in r.json()])
        if s == "SELECT profile,cart FROM users WHERE id=?":
            r = self.http.get("/users", params={"select": "profile,cart", "id": f"eq.{params[0]}", "limit": 1})
            r.raise_for_status()
            return _Rows([(x["profile"], x["cart"]) for x in r.json()])
        if s == "UPDATE users SET cart=? WHERE id=?":
            self.http.patch("/users", params={"id": f"eq.{params[1]}"}, json={"cart": params[0]}).raise_for_status()
            return _Rows([])
        if s == "SELECT email FROM users WHERE id=?":
            r = self.http.get("/users", params={"select": "email", "id": f"eq.{params[0]}", "limit": 1})
            r.raise_for_status()
            return _Rows([(x["email"],) for x in r.json()])
        if s == "UPDATE users SET profile=? WHERE id=?":
            self.http.patch("/users", params={"id": f"eq.{params[1]}"}, json={"profile": params[0]}).raise_for_status()
            return _Rows([])
        if s == "DELETE FROM confirmations WHERE user_id=?":
            self.http.delete("/confirmations", params={"user_id": f"eq.{params[0]}"}).raise_for_status()
            return _Rows([])
        if s == "INSERT INTO confirmations(id,user_id,snapshot,chat_id,expires) VALUES(?,?,?,?,?)":
            cid, uid, snapshot, chat_id, expires = params
            self.http.post("/confirmations", json={"id": cid, "user_id": uid, "snapshot": snapshot, "chat_id": chat_id, "expires": expires}).raise_for_status()
            return _Rows([])
        if s == "UPDATE confirmations SET chat_id=? WHERE id=? AND user_id=?":
            self.http.patch("/confirmations", params={"id": f"eq.{params[1]}", "user_id": f"eq.{params[2]}"}, json={"chat_id": params[0]}).raise_for_status()
            return _Rows([])
        if s == "UPDATE confirmations SET snapshot=? WHERE id=? AND user_id=?":
            self.http.patch("/confirmations", params={"id": f"eq.{params[1]}", "user_id": f"eq.{params[2]}"}, json={"snapshot": params[0]}).raise_for_status()
            return _Rows([])
        if s == "SELECT id FROM confirmations WHERE user_id=? AND chat_id=? AND expires>?":
            r = self.http.get("/confirmations", params={"select": "id", "user_id": f"eq.{params[0]}", "chat_id": f"eq.{params[1]}", "expires": f"gt.{params[2]}", "limit": 1})
            r.raise_for_status()
            return _Rows([(x["id"],) for x in r.json()])
        if s == "SELECT id FROM confirmations WHERE user_id=? AND chat_id IS NULL AND expires>?":
            r = self.http.get("/confirmations", params={"select": "id", "user_id": f"eq.{params[0]}", "chat_id": "is.null", "expires": f"gt.{params[1]}", "limit": 1})
            r.raise_for_status()
            return _Rows([(x["id"],) for x in r.json()])
        if s == "SELECT id FROM confirmations WHERE user_id=? AND expires>?":
            r = self.http.get("/confirmations", params={"select": "id", "user_id": f"eq.{params[0]}", "expires": f"gt.{params[1]}", "limit": 1})
            r.raise_for_status()
            return _Rows([(x["id"],) for x in r.json()])
        if s == "SELECT snapshot FROM confirmations WHERE id=? AND user_id=? AND expires>?":
            r = self.http.get("/confirmations", params={"select": "snapshot", "id": f"eq.{params[0]}", "user_id": f"eq.{params[1]}", "expires": f"gt.{params[2]}", "limit": 1})
            r.raise_for_status()
            return _Rows([(x["snapshot"],) for x in r.json()])
        if s == "DELETE FROM confirmations WHERE id=? AND user_id=? AND expires>? RETURNING snapshot":
            r = self.http.delete(
                "/confirmations",
                params={"id": f"eq.{params[0]}", "user_id": f"eq.{params[1]}", "expires": f"gt.{params[2]}"},
                headers={"Prefer": "return=representation"},
            )
            r.raise_for_status()
            return _Rows([(x["snapshot"],) for x in r.json()])
        if s == "DELETE FROM confirmations WHERE id=?":
            self.http.delete("/confirmations", params={"id": f"eq.{params[0]}"}).raise_for_status()
            return _Rows([])
        if s == "INSERT INTO orders(id,user_id,body,placed) VALUES(?,?,?,?)":
            oid, uid, body, placed = params
            self.http.post("/orders", json={"id": oid, "user_id": uid, "body": body, "placed": placed, "cancelled": 0}).raise_for_status()
            return _Rows([])
        if s == "DELETE FROM orders WHERE id=? AND user_id=?":
            self.http.delete("/orders", params={"id": f"eq.{params[0]}", "user_id": f"eq.{params[1]}"}).raise_for_status()
            return _Rows([])
        if s == "SELECT placed,cancelled,body FROM orders WHERE id=? AND user_id=?":
            r = self.http.get("/orders", params={"select": "placed,cancelled,body", "id": f"eq.{params[0]}", "user_id": f"eq.{params[1]}", "limit": 1})
            r.raise_for_status()
            return _Rows([(x["placed"], x["cancelled"], x["body"]) for x in r.json()])
        if s == "UPDATE orders SET cancelled=1 WHERE id=?":
            self.http.patch("/orders", params={"id": f"eq.{params[0]}"}, json={"cancelled": 1}).raise_for_status()
            return _Rows([])
        if s == "SELECT id,placed,cancelled,body FROM orders WHERE user_id=? ORDER BY placed DESC LIMIT 20":
            r = self.http.get("/orders", params={"select": "id,placed,cancelled,body", "user_id": f"eq.{params[0]}", "order": "placed.desc", "limit": 20})
            r.raise_for_status()
            return _Rows([(x["id"], x["placed"], x["cancelled"], x["body"]) for x in r.json()])
        if s == "INSERT INTO users(email,password,token,token_expires,google_sub,onboarding_complete,profile,cart) VALUES(?,?,?,?,?,?,?,?)":
            email, password, token, token_expires, google_sub, onboarding_complete, profile, cart = params
            r = self.http.post("/users", json={"email": email, "password": password, "token": token, "token_expires": token_expires,
                                               "google_sub": google_sub, "onboarding_complete": onboarding_complete, "profile": profile, "cart": cart})
            if r.status_code == 400 and "token_expires" in r.text:
                r = self.http.post("/users", json={"email": email, "password": password, "token": token, "google_sub": google_sub,
                                                   "onboarding_complete": onboarding_complete, "profile": profile, "cart": cart})
            if r.status_code == 409:
                raise sqlite3.IntegrityError(r.text)
            r.raise_for_status()
            return _Rows([])
        if s == "SELECT id,onboarding_complete FROM users WHERE google_sub=?":
            r = self.http.get("/users", params={"select": "id,onboarding_complete", "google_sub": f"eq.{params[0]}", "limit": 1})
            r.raise_for_status()
            return _Rows([(x["id"], x.get("onboarding_complete", 1)) for x in r.json()])
        if s == "SELECT id,password,google_sub FROM users WHERE email=?":
            r = self.http.get("/users", params={"select": "id,password,google_sub", "email": f"eq.{params[0]}", "limit": 1})
            r.raise_for_status()
            return _Rows([(x["id"], x.get("password"), x.get("google_sub")) for x in r.json()])
        if s == "SELECT email,onboarding_complete,google_sub FROM users WHERE id=?":
            r = self.http.get("/users", params={"select": "email,onboarding_complete,google_sub,password", "id": f"eq.{params[0]}", "limit": 1})
            r.raise_for_status()
            return _Rows([(x["email"], x.get("onboarding_complete", 1), x.get("google_sub"), bool(x.get("password"))) for x in r.json()])
        if s == "UPDATE users SET password=? WHERE id=?":
            self.http.patch("/users", params={"id": f"eq.{params[1]}"}, json={"password": params[0]}).raise_for_status()
            return _Rows([])
        if s == "UPDATE users SET profile=?,onboarding_complete=1 WHERE id=?":
            self.http.patch("/users", params={"id": f"eq.{params[1]}"}, json={"profile": params[0], "onboarding_complete": 1}).raise_for_status()
            return _Rows([])
        if s == "INSERT INTO sessions(id,user_id,csrf_token,expires) VALUES(?,?,?,?)":
            sid, uid, csrf, expires = params
            self.http.post("/sessions", json={"id": sid, "user_id": uid, "csrf_token": csrf, "expires": expires}).raise_for_status()
            return _Rows([])
        if s == "SELECT user_id,csrf_token,expires FROM sessions WHERE id=?":
            r = self.http.get("/sessions", params={"select": "user_id,csrf_token,expires", "id": f"eq.{params[0]}", "limit": 1})
            r.raise_for_status()
            return _Rows([(x["user_id"], x["csrf_token"], x["expires"]) for x in r.json()])
        if s == "DELETE FROM sessions WHERE id=?":
            self.http.delete("/sessions", params={"id": f"eq.{params[0]}"}).raise_for_status()
            return _Rows([])
        if s == "DELETE FROM sessions WHERE user_id=?":
            self.http.delete("/sessions", params={"user_id": f"eq.{params[0]}"}).raise_for_status()
            return _Rows([])
        if s == "INSERT INTO mcp_tokens(token_hash,user_id,kind,expires) VALUES(?,?,?,?)":
            th, uid, kind, exp = params
            self.http.post("/mcp_tokens", json={"token_hash": th, "user_id": uid, "kind": kind, "expires": exp}).raise_for_status()
            return _Rows([])
        if s == "SELECT user_id,expires FROM mcp_tokens WHERE token_hash=?":
            r = self.http.get("/mcp_tokens", params={"select": "user_id,expires", "token_hash": f"eq.{params[0]}", "limit": 1})
            r.raise_for_status()
            return _Rows([(x["user_id"], x["expires"]) for x in r.json()])
        if s == "DELETE FROM mcp_tokens WHERE user_id=?":
            self.http.delete("/mcp_tokens", params={"user_id": f"eq.{params[0]}"}).raise_for_status()
            return _Rows([])
        if s == "INSERT INTO oauth_states(state,nonce,code_verifier,expires) VALUES(?,?,?,?)":
            st, nonce, verifier, expires = params
            self.http.post("/oauth_states", json={"state": st, "nonce": nonce, "code_verifier": verifier, "expires": expires}).raise_for_status()
            return _Rows([])
        if s == "SELECT nonce,code_verifier,expires FROM oauth_states WHERE state=?":
            r = self.http.get("/oauth_states", params={"select": "nonce,code_verifier,expires", "state": f"eq.{params[0]}", "limit": 1})
            r.raise_for_status()
            return _Rows([(x["nonce"], x["code_verifier"], x["expires"]) for x in r.json()])
        if s == "DELETE FROM oauth_states WHERE state=?":
            self.http.delete("/oauth_states", params={"state": f"eq.{params[0]}"}).raise_for_status()
            return _Rows([])
        if s == "DELETE FROM email_otps WHERE email=?":
            self.http.delete("/email_otps", params={"email": f"eq.{params[0]}"}).raise_for_status()
            return _Rows([])
        if s == "INSERT INTO email_otps(email,otp_hash,payload,attempts,expires) VALUES(?,?,?,0,?)":
            em, oh, pl, exp = params
            self.http.post("/email_otps", json={"email": em, "otp_hash": oh, "payload": pl, "attempts": 0, "expires": exp}).raise_for_status()
            return _Rows([])
        if s == "SELECT otp_hash,payload,attempts,expires FROM email_otps WHERE email=?":
            r = self.http.get("/email_otps", params={"select": "otp_hash,payload,attempts,expires", "email": f"eq.{params[0]}", "limit": 1})
            r.raise_for_status()
            return _Rows([(x["otp_hash"], x["payload"], x.get("attempts", 0), x["expires"]) for x in r.json()])
        if s == "UPDATE email_otps SET attempts=? WHERE email=?":
            self.http.patch("/email_otps", params={"email": f"eq.{params[1]}"}, json={"attempts": params[0]}).raise_for_status()
            return _Rows([])
        if s == "INSERT INTO group_orders(id,host_user_id,restaurant_id,items,expires,closed) VALUES(?,?,?,?,?,0)":
            gid, huid, rid, items_s, exp = params
            self.http.post("/group_orders", json={"id": gid, "host_user_id": huid, "restaurant_id": rid, "items": items_s, "expires": exp, "closed": 0}).raise_for_status()
            return _Rows([])
        if s == "SELECT host_user_id,restaurant_id,items,expires,closed FROM group_orders WHERE id=?":
            r = self.http.get("/group_orders", params={"select": "host_user_id,restaurant_id,items,expires,closed", "id": f"eq.{params[0]}", "limit": 1})
            r.raise_for_status()
            return _Rows([(x["host_user_id"], x["restaurant_id"], x["items"], x["expires"], x.get("closed", 0)) for x in r.json()])
        if s == "UPDATE group_orders SET items=? WHERE id=?":
            self.http.patch("/group_orders", params={"id": f"eq.{params[1]}"}, json={"items": params[0]}).raise_for_status()
            return _Rows([])
        if s == "UPDATE group_orders SET closed=1 WHERE id=?":
            self.http.patch("/group_orders", params={"id": f"eq.{params[0]}"}, json={"closed": 1}).raise_for_status()
            return _Rows([])
        raise NotImplementedError(f"Unsupported Supabase query: {s}")

    def execute(self, sql, params=()):
        if self.is_pg:
            cur = self.conn.cursor()
            cur.execute(sql.replace("?", "%s"), params)
            return cur
        if self.is_supabase:
            return self._sb_exec(sql, params)
        with self._lock:
            return _Rows(self.conn.execute(sql, params).fetchall())

    def __enter__(self):
        if self.conn:
            if not self.is_pg:
                self._lock.acquire()
            self.conn.__enter__()
        return self

    def __exit__(self, *args):
        if self.conn:
            try:
                return self.conn.__exit__(*args)
            finally:
                if not self.is_pg:
                    self._lock.release()
        return False

db = _DB()
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
empty = lambda: {"items": {}, "avoid": [], "max_total": None}
_USER_LOCKS: dict[int, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()

def _user_lock(uid: int) -> threading.Lock:
    with _LOCKS_GUARD:
        return _USER_LOCKS.setdefault(uid, threading.Lock())

class TwiggyError(ValueError):
    """Structured error with code, plain message, and actionable next step (no stack traces)."""
    def __init__(self, code: str, message: str, next_step: str, checks: dict | None = None):
        self.code = code
        self.message = message
        self.next_step = next_step
        self.checks = checks
        extra = f" | checks={json.dumps(checks)}" if checks else ""
        super().__init__(f"[{code}] {message}. Next: {next_step}{extra}")

def allergens(names):
    out = set()
    for n in names or []:
        n = n.strip().lower()
        found = ALIASES.get(n, [n])
        if not set(found) <= ALLERGENS:  # fail closed
            raise TwiggyError("UNKNOWN_ALLERGEN", f"Unknown allergen '{n}'", f"Use one of {sorted(ALLERGENS)}")
        out.update(found)
    return out

def _normalize_email(email: str | None) -> str | None:
    if not email:
        return None
    return email.strip().lower()

def ensure_email_available(email: str):
    norm = _normalize_email(email)
    if not norm or "@" not in norm or "." not in norm.split("@", 1)[-1]:
        raise ValueError("Please enter a valid email address")
    existing = db.execute("SELECT id,password,google_sub FROM users WHERE email=?", (norm,)).fetchone()
    if existing:
        if existing[2] and not existing[1]:
            raise ValueError("This email is already registered with Google Sign-In. Please click 'Continue with Google'.")
        raise ValueError("An account with this email already exists. Please sign in.")
    return norm

def _resolve_city_coords(city, lat=None, lng=None, exact_gps=False):
    cx, cy = _city_coords(city)
    if lat is not None and lng is not None:
        _validate_coords(lat, lng)
        la, lo = float(lat), float(lng)
        if exact_gps or _distance_km(la, lo, cx, cy) <= 60.0:
            return la, lo, "gps"
    return cx, cy, "city_centre"

def _build_profile(p):
    if p.get("diet") not in DIETS: raise ValueError("diet must be veg, jain, eggetarian or nonveg")
    cities = {r["city"].lower(): r["city"] for r in R.values()}
    city = cities.get(str(p.get("city", "")).lower())
    if not city: raise ValueError(f"city must be one of {sorted(cities.values())}")
    la, lo, src = _resolve_city_coords(city, p.get("lat"), p.get("lng"))
    return {"diet": p["diet"], "allergens": sorted(allergens(p.get("allergens"))), "city": city,
            "budget": int(p.get("budget") or 500), "address": p.get("address"),
            "lat": la, "lng": lo, "eta_location_source": src}

TOKEN_TTL_SECONDS = int(os.getenv("MCP_TOKEN_TTL_SECONDS", str(30 * 86400)))

def make_user(p, email=None, password=None, ttl_seconds=None):
    norm_email = ensure_email_available(email) if email else None
    profile = _build_profile(p)
    if password:
        salt = secrets.token_hex(16)
        password = salt + ":" + hashlib.scrypt(password.encode(), salt=salt.encode(), n=2**14, r=8, p=1).hex()
    token = secrets.token_urlsafe(32)
    expires = time.time() + (TOKEN_TTL_SECONDS if ttl_seconds is None else ttl_seconds)
    with db:
        db.execute("INSERT INTO users(email,password,token,token_expires,profile,cart) VALUES(?,?,?,?,?,?)",
                   (norm_email, password, sha(token), expires, json.dumps(profile), json.dumps(empty())))
    return token

def _otp_email_html(otp: str, title: str = "Verify your email address", subtitle: str = "Use the 6-digit verification code below to finish creating your Twiggy Genie account.") -> str:
    return f"""<!DOCTYPE html>
<html>
<body style="margin:0;padding:0;background:#f6f6f8;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#18181b;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="padding:32px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:480px;background:#ffffff;border-radius:20px;border:1px solid #e4e4e7;overflow:hidden;box-shadow:0 8px 24px rgba(24,24,27,0.06);">
          <tr>
            <td style="background:#D94E1F;padding:24px 28px;color:#ffffff;">
              <div style="font-size:20px;font-weight:800;letter-spacing:-0.3px;">twiggy</div>
              <div style="font-size:13px;opacity:0.9;margin-top:4px;">Safe AI Food Ordering</div>
            </td>
          </tr>
          <tr>
            <td style="padding:28px;">
              <h1 style="margin:0 0 10px;font-size:20px;font-weight:700;color:#18181b;">{title}</h1>
              <p style="margin:0 0 22px;font-size:14px;line-height:1.6;color:#52525b;">
                {subtitle}
              </p>
              <div style="background:#FFF3EE;border:1px solid #fed7aa;border-radius:14px;padding:18px;text-align:center;margin-bottom:22px;">
                <span style="font-size:32px;font-weight:800;letter-spacing:8px;color:#D94E1F;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;">{otp}</span>
              </div>
              <p style="margin:0 0 8px;font-size:13px;color:#52525b;">
                This code expires in <strong>10 minutes</strong>.
              </p>
              <p style="margin:0;font-size:12px;color:#71717a;">
                If you didn&apos;t request this code, you can safely ignore this email.
              </p>
            </td>
          </tr>
          <tr>
            <td style="padding:16px 28px;background:#fafafa;border-top:1px solid #f4f4f5;font-size:11px;color:#71717a;text-align:center;">
              Twiggy Genie · Allergy &amp; diet guardrails enforced in code
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

def _send_otp_email(to_email: str, otp: str, purpose: str = "signup") -> bool:
    if purpose == "reset":
        subject = f"Reset your Twiggy password: {otp}"
        text_body = f"Your Twiggy Genie password reset code is {otp}. It expires in 10 minutes."
        html_body = _otp_email_html(
            otp,
            title="Reset your password",
            subtitle="Use the 6-digit verification code below to set a new password for your Twiggy Genie account.",
        )
    else:
        subject = f"Your Twiggy verification code: {otp}"
        text_body = f"Your Twiggy Genie verification code is {otp}. It expires in 10 minutes."
        html_body = _otp_email_html(otp)

    if brevo_key := os.getenv("BREVO_API_KEY"):
        sender_email = os.getenv("BREVO_SENDER_EMAIL") or os.getenv("SMTP_USER", "")
        if sender_email:
            try:
                r = httpx.post(
                    "https://api.brevo.com/v3/smtp/email",
                    headers={"api-key": brevo_key, "Content-Type": "application/json"},
                    json={
                        "sender": {"name": "Twiggy Genie", "email": sender_email},
                        "to": [{"email": to_email}],
                        "subject": subject,
                        "textContent": text_body,
                        "htmlContent": html_body,
                    },
                    timeout=10.0,
                )
                if r.status_code in (200, 201, 202):
                    return True
            except Exception:
                pass

    if resend_key := os.getenv("RESEND_API_KEY"):
        resend_from = os.getenv("RESEND_FROM") or os.getenv("SMTP_FROM", "")
        if not resend_from or "@gmail.com" in resend_from.lower():
            resend_from = "Twiggy Genie <onboarding@resend.dev>"
        try:
            r = httpx.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {resend_key}", "Content-Type": "application/json"},
                json={
                    "from": resend_from,
                    "to": [to_email],
                    "subject": subject,
                    "text": text_body,
                    "html": html_body,
                },
                timeout=10.0,
            )
            if r.status_code in (200, 201):
                return True
        except Exception:
            pass

    host = os.getenv("SMTP_HOST", "")
    user = os.getenv("SMTP_USER", "")
    pwd = os.getenv("SMTP_PASS", "")
    if not (host and user and pwd):
        return False
    port = int(os.getenv("SMTP_PORT", "587"))
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = os.getenv("SMTP_FROM", user)
    msg["To"] = to_email
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    try:
        with smtplib.SMTP(host, port, timeout=10) as s:
            s.starttls()
            s.login(user, pwd)
            s.send_message(msg)
        return True
    except Exception:
        # Render Free Tier blocks outbound SMTP ports (25/465/587); fall back gracefully instead of 500
        return False

def request_signup_otp(email: str, password: str, profile_input: dict) -> dict:
    norm_email = ensure_email_available(email)
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters")
    profile = _build_profile(profile_input)
    salt = secrets.token_hex(16)
    pw_hash = salt + ":" + hashlib.scrypt(password.encode(), salt=salt.encode(), n=2**14, r=8, p=1).hex()
    otp = str(secrets.randbelow(900000) + 100000)
    payload = json.dumps({"password_hash": pw_hash, "profile": profile})
    with db:
        db.execute("DELETE FROM email_otps WHERE email=?", (norm_email,))
        db.execute("INSERT INTO email_otps(email,otp_hash,payload,attempts,expires) VALUES(?,?,?,0,?)",
                   (norm_email, sha(otp), payload, time.time() + 600))
    sent_email = _send_otp_email(norm_email, otp)
    if not sent_email:
        if os.getenv("ALLOW_DEMO_OTP") == "1":
            return {"sent": True, "email": norm_email, "delivery": "demo", "demo_otp": otp}
        raise ValueError("Could not send verification email. Please try again later.")
    return {"sent": True, "email": norm_email, "delivery": "email"}

def verify_signup_otp(email: str, otp: str) -> str:
    norm_email = ensure_email_available(email)
    row = db.execute("SELECT otp_hash,payload,attempts,expires FROM email_otps WHERE email=?", (norm_email,)).fetchone()
    if not row:
        raise ValueError("No pending OTP found for this email. Please request a new code.")
    otp_hash, payload_str, attempts, expires = row
    if expires <= time.time():
        with db:
            db.execute("DELETE FROM email_otps WHERE email=?", (norm_email,))
        raise ValueError("OTP expired. Please request a new code.")
    if not secrets.compare_digest(otp_hash, sha(str(otp).strip())):
        next_attempts = int(attempts) + 1
        with db:
            if next_attempts >= 5:
                db.execute("DELETE FROM email_otps WHERE email=?", (norm_email,))
            else:
                db.execute("UPDATE email_otps SET attempts=? WHERE email=?", (next_attempts, norm_email))
        if next_attempts >= 5:
            raise ValueError("Too many incorrect OTP attempts. Please request a new code.")
        raise ValueError("Invalid OTP code. Please try again.")
    data = json.loads(payload_str)
    with db:
        db.execute("DELETE FROM email_otps WHERE email=?", (norm_email,))
    token = secrets.token_urlsafe(32)
    expires = time.time() + TOKEN_TTL_SECONDS
    with db:
        db.execute("INSERT INTO users(email,password,token,token_expires,profile,cart) VALUES(?,?,?,?,?,?)",
                   (norm_email, data["password_hash"], sha(token), expires, json.dumps(data["profile"]), json.dumps(empty())))
    return token

def request_password_reset_otp(email: str) -> dict:
    norm_email = _normalize_email(email)
    if not norm_email or "@" not in norm_email:
        raise ValueError("Please enter a valid email address")
    row = db.execute("SELECT id,password,google_sub FROM users WHERE email=?", (norm_email,)).fetchone()
    if row:
        key = f"reset:{norm_email}"
        otp = str(secrets.randbelow(900000) + 100000)
        payload = json.dumps({"user_id": row[0]})
        with db:
            db.execute("DELETE FROM email_otps WHERE email=?", (key,))
            db.execute("INSERT INTO email_otps(email,otp_hash,payload,attempts,expires) VALUES(?,?,?,0,?)",
                       (key, sha(otp), payload, time.time() + 600))
        try:
            _send_otp_email(norm_email, otp, purpose="reset")
        except Exception:
            pass
    return {"sent": True, "email": norm_email, "delivery": "email"}

def verify_password_reset_otp(email: str, otp: str, new_password: str) -> str:
    norm_email = _normalize_email(email)
    if not norm_email:
        raise ValueError("Please enter a valid email address")
    if not new_password or len(new_password) < 8:
        raise ValueError("New password must be at least 8 characters")
    key = f"reset:{norm_email}"
    row = db.execute("SELECT otp_hash,payload,attempts,expires FROM email_otps WHERE email=?", (key,)).fetchone()
    if not row:
        raise ValueError("No pending reset OTP found. Please request a new code.")
    otp_hash, payload_str, attempts, expires = row
    if expires <= time.time():
        with db:
            db.execute("DELETE FROM email_otps WHERE email=?", (key,))
        raise ValueError("OTP expired. Please request a new code.")
    if not secrets.compare_digest(otp_hash, sha(str(otp).strip())):
        next_attempts = int(attempts) + 1
        with db:
            if next_attempts >= 5:
                db.execute("DELETE FROM email_otps WHERE email=?", (key,))
            else:
                db.execute("UPDATE email_otps SET attempts=? WHERE email=?", (next_attempts, key))
        if next_attempts >= 5:
            raise ValueError("Too many incorrect OTP attempts. Please request a new code.")
        raise ValueError("Invalid OTP code. Please try again.")
    uid = json.loads(payload_str)["user_id"]
    with db:
        db.execute("DELETE FROM email_otps WHERE email=?", (key,))
        db.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        db.execute("DELETE FROM mcp_tokens WHERE user_id=?", (uid,))
    set_password(uid, new_password)
    return rotate_mcp_token(uid)

def issue_token(uid: int, kind: str = "session", ttl_seconds: int | None = None) -> str:
    """Issue a session-scoped bearer token without disturbing the user's persistent MCP token."""
    token = secrets.token_urlsafe(32)
    expires = time.time() + (7 * 86400 if ttl_seconds is None else ttl_seconds)
    with db:
        db.execute("INSERT INTO mcp_tokens(token_hash,user_id,kind,expires) VALUES(?,?,?,?)",
                   (sha(token), uid, kind, expires))
    return token

def login(email, password):
    norm_email = _normalize_email(email)
    row = db.execute("SELECT id,password,google_sub FROM users WHERE email=?", (norm_email,)).fetchone()
    if row and not row[1] and row[2]:
        raise ValueError("This account uses Google Sign-In. Please click 'Continue with Google'.")
    if row and row[1]:
        salt, digest = row[1].split(":")
        if secrets.compare_digest(digest, hashlib.scrypt(password.encode(), salt=salt.encode(), n=2**14, r=8, p=1).hex()):
            return issue_token(row[0], kind="session")
    raise ValueError("Wrong email or password")

def auth(token):
    if not token:
        return None
    row = db.execute("SELECT id,token_expires FROM users WHERE token=?", (sha(token),)).fetchone()
    if row:
        if row[1] is not None and row[1] <= time.time():
            return None
        return row[0]
    trow = db.execute("SELECT user_id,expires FROM mcp_tokens WHERE token_hash=?", (sha(token),)).fetchone()
    if not trow or (trow[1] is not None and trow[1] <= time.time()):
        return None
    return trow[0]

def load(uid):
    p, c = db.execute("SELECT profile,cart FROM users WHERE id=?", (uid,)).fetchone()
    return json.loads(p), json.loads(c)

def is_open(r):
    now = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%H:%M")
    a, b = r["open_hours"].split("-")
    return r["is_open"] and (a <= now < b if a < b else now >= a or now < b)


def city_open_status(city: str) -> dict:
    """Check whether any restaurant in `city` is open right now; if not, return the next opening time."""
    now = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%H:%M")
    city_rs = [r for r in R.values() if r["city"].lower() == (city or "").lower()]
    open_now = [r for r in city_rs if is_open(r)]
    if open_now:
        return {"open": True, "count": len(open_now), "next_open": None}
    opens = sorted({r["open_hours"].split("-")[0] for r in city_rs if r.get("is_open")})
    if not opens:
        return {"open": False, "count": 0, "next_open": None}
    upcoming = [t for t in opens if t > now]
    next_open = upcoming[0] if upcoming else opens[0]
    return {"open": False, "count": 0, "next_open": next_open}

def _validate_coords(lat, lng):
    if lat is not None and not (-90 <= float(lat) <= 90):
        raise ValueError("Latitude must be between -90 and 90")
    if lng is not None and not (-180 <= float(lng) <= 180):
        raise ValueError("Longitude must be between -180 and 180")

def travel_minutes_between(lat1, lng1, lat2, lng2):
    dist_km = _distance_km(lat1, lng1, lat2, lng2)
    return round(dist_km / 20 * 60), round(dist_km, 1)  # 20 km/h city speed

def eta(p, r, prep):
    travel, _ = travel_minutes_between(p["lat"], p["lng"], r["lat"], r["lng"])
    return round(prep + travel)

def problem(p, d, avoid):
    r = R[d["restaurant_id"]]
    user_avoid = set(p["allergens"]) | set(avoid)
    raw_allergens = d.get("allergens")
    if raw_allergens is None:
        if user_avoid:
            return "allergen information unavailable"
        dish_allergens = set()
    else:
        dish_allergens = set(raw_allergens)
    bad = dish_allergens & user_avoid
    if bad: return f"contains allergen: {', '.join(sorted(bad))}"
    if d["veg_type"] not in DIETS[p["diet"]] or (p["diet"] == "jain" and not d["jain_friendly"]):
        return f"breaks your {p['diet']} diet"
    if r["city"] != p["city"]: return "restaurant does not deliver to your city"
    if not is_open(r): return f"restaurant is closed (open hours: {r['open_hours']})"

def dish(p, d, origin=None):  # restaurant description is deliberately never exposed (prompt injection)
    r = R[d["restaurant_id"]]
    ref = origin or p
    travel, _ = travel_minutes_between(ref["lat"], ref["lng"], r["lat"], r["lng"])
    exact_prep = d["prep_minutes"]
    raw_allergens = d.get("allergens")
    return {"dish_id": d["id"], "name": d["name"], "restaurant_id": r["id"], "restaurant": r["name"],
            "cuisine": r["cuisine"], "price": d["price"], "spice_level": d["spice_level"],
            "allergens": list(raw_allergens) if raw_allergens is not None else [], "rating": d["rating"],
            "prep_minutes": exact_prep, "travel_minutes": travel, "eta_minutes": round(exact_prep + travel)}

def _search_reason(p, d, x, min_spice=None, max_spice=None):
    parts = [f"Within ₹{p['budget']} budget" if d["price"] <= p["budget"] else f"₹{d['price']} (above ₹{p['budget']} budget)"]
    parts.append(f"{x['rating']}★")
    parts.append(f"{x['eta_minutes']} min ETA")
    if min_spice is not None or max_spice is not None:
        parts.append(f"spice {d['spice_level']}/5")
    return " · ".join(parts)

def _relax_suggestions(query=None, cuisine=None, max_price=None, min_rating=None, max_eta=None,
                       min_spice=None, max_spice=None, veg_only=False):
    suggestions = []
    if max_price is not None:
        suggestions.append(f"Raise max_price above ₹{max_price}")
    if max_eta is not None:
        suggestions.append(f"Increase max_eta above {max_eta} min")
    if min_rating is not None:
        suggestions.append(f"Lower min_rating below {min_rating}")
    if min_spice is not None or max_spice is not None:
        suggestions.append("Widen spice level range (min_spice / max_spice)")
    if cuisine:
        suggestions.append(f"Remove the '{cuisine}' cuisine filter")
    if query:
        suggestions.append(f"Use a shorter or different keyword instead of '{query}'")
    if veg_only:
        suggestions.append("Set veg_only=false if your diet allows egg or non-veg")
    if not suggestions:
        suggestions.append("Try searching across another cuisine or increasing your price/ETA limits")
    return suggestions

SWEETS = {"chocolate brownie", "fruit custard", "gulab jamun", "rasmalai", "peanut chikki"}
SWEET_WORDS = {"sweet", "sweets", "dessert", "desserts", "meetha", "mithai"}

def _save_avoid(uid, avoid_allergens):
    extra = allergens(avoid_allergens)
    if not extra:
        return set()
    _, c = load(uid)
    merged = sorted(set(c["avoid"]) | extra)
    if merged != c["avoid"]:
        c["avoid"] = merged
        save(uid, c)
    return extra

def search_detailed(uid, query=None, cuisine=None, max_price=None, min_rating=None, max_eta=None,
                    min_spice=None, max_spice=None, veg_only=False, avoid_allergens=None, restaurant_id=None, limit=8, exclude_names=None):
    _save_avoid(uid, avoid_allergens)
    p, c = load(uid)
    query = query and query.lower().replace("biriyani", "biryani")
    excluded = {base_name(n) for n in exclude_names or []}
    avoid = set(c["avoid"]) | allergens(avoid_allergens)
    out = []
    target_spice = ((min_spice + max_spice) / 2.0) if (min_spice is not None and max_spice is not None) else (min_spice if min_spice is not None else max_spice)
    for d in D.values():
        r = R[d["restaurant_id"]]
        if problem(p, d, avoid) or base_name(d["name"]) in excluded: continue
        x = dish(p, d)
        if ((restaurant_id and r["id"] != restaurant_id)
            or (query and (base_name(d["name"]) not in SWEETS if query.lower() in SWEET_WORDS
                          else query.lower() not in f"{d['name']} {r['name']} {r['cuisine']}".lower()))
            or (cuisine and cuisine.lower() != r["cuisine"].lower())
            or (max_price is not None and d["price"] > max_price)
            or (min_rating is not None and d["rating"] < min_rating)
            or (max_eta is not None and x["eta_minutes"] > max_eta)
            or (min_spice is not None and d["spice_level"] < min_spice)
            or (max_spice is not None and d["spice_level"] > max_spice)
            or (veg_only and d["veg_type"] != "veg")): continue
        x["reason"] = _search_reason(p, d, x, min_spice, max_spice)
        x["_budget_miss"] = 0 if d["price"] <= p["budget"] else 1
        x["_spice_dist"] = abs(d["spice_level"] - target_spice) if target_spice is not None else 0
        out.append(x)
    out.sort(key=lambda x: (x["_budget_miss"], x["_spice_dist"], -x["rating"], x["eta_minutes"], x["price"]))
    trimmed = []
    for x in out[:limit]:
        x.pop("_budget_miss", None)
        x.pop("_spice_dist", None)
        trimmed.append(x)
    relax = [] if trimmed or restaurant_id else _relax_suggestions(
        query=query, cuisine=cuisine, max_price=max_price, min_rating=min_rating,
        max_eta=max_eta, min_spice=min_spice, max_spice=max_spice, veg_only=veg_only,
    )
    return {"dishes": trimmed, "relax_suggestions": relax}

def search(uid, query=None, cuisine=None, max_price=None, min_rating=None, max_eta=None,
           min_spice=None, max_spice=None, veg_only=False, avoid_allergens=None, restaurant_id=None, limit=8, exclude_names=None):
    return search_detailed(uid, query, cuisine, max_price, min_rating, max_eta,
                           min_spice, max_spice, veg_only, avoid_allergens, restaurant_id, limit, exclude_names)["dishes"]


def diagnose_no_match(uid, query=None, cuisine=None, max_price=None, min_rating=None, max_eta=None,
                      min_spice=None, max_spice=None, veg_only=False, avoid_allergens=None, exclude_names=None):
    """Find which non-safety constraint blocked all matches and return one safe open option (never relaxing diet/allergens)."""
    base = dict(query=query, cuisine=cuisine, max_price=max_price, min_rating=min_rating, max_eta=max_eta,
                min_spice=min_spice, max_spice=max_spice, veg_only=veg_only,
                avoid_allergens=avoid_allergens, exclude_names=exclude_names, limit=1)
    checks = []
    if max_price is not None:
        checks.append(("max_price", f"price under ₹{max_price}", {**base, "max_price": None}))
    if max_eta is not None:
        checks.append(("max_eta", f"delivery under {max_eta} min", {**base, "max_eta": None}))
    if min_spice is not None or max_spice is not None:
        checks.append(("spice", "spice level", {**base, "min_spice": None, "max_spice": None}))
    if cuisine:
        checks.append(("cuisine", f"cuisine '{cuisine}'", {**base, "cuisine": None}))
    if query:
        checks.append(("query", f"'{query}'", {**base, "query": None}))
    for key, label, relaxed in checks:
        hits = search_detailed(uid, **relaxed)["dishes"]
        if hits:
            d = hits[0]
            return {
                "blocking": label,
                "key": key,
                "option": d,
                "message": (
                    f"Nothing matched because of {label}. "
                    f"Closest safe option: {d['name']} from {d['restaurant']} (₹{d['price']}, {d['eta_minutes']} min)."
                ),
            }
    any_safe = search_detailed(uid, avoid_allergens=avoid_allergens, limit=1)["dishes"]
    if any_safe:
        d = any_safe[0]
        return {
            "blocking": "combined filters",
            "key": "filters",
            "option": d,
            "message": (
                f"No dishes matched all filters together. "
                f"Safe option available now: {d['name']} from {d['restaurant']} (₹{d['price']}, {d['eta_minutes']} min)."
            ),
        }
    return {
        "blocking": "diet and allergen restrictions",
        "key": "safety",
        "option": None,
        "message": "No open dishes match your diet and allergen restrictions right now.",
    }

def base_name(name):
    """'Dabeli (Large)' and 'Dabeli (Regular)' are the same dish to a person."""
    return re.sub(r"\s*\(.*?\)", "", name).strip().lower()

def lift_limit(uid):
    c = load(uid)[1]
    if c["max_total"] is not None:
        c["max_total"] = None
        save(uid, c)
        clear_confirmations(uid)

def view(uid):
    p, c = load(uid)
    items = [{**dish(p, D[i]), "quantity": q} for i, q in c["items"].items()]
    total = sum(x["price"] * x["quantity"] for x in items)
    return {"items": items, "total": total, "max_total": c["max_total"], "avoiding": sorted(set(p["allergens"]) | set(c["avoid"])),
            "over_budget": total > p["budget"], "eta_minutes": max((x["eta_minutes"] for x in items), default=0)}

def save(uid, cart):
    with db: db.execute("UPDATE users SET cart=? WHERE id=?", (json.dumps(cart), uid))

def clear_confirmations(uid):
    with db: db.execute("DELETE FROM confirmations WHERE user_id=?", (uid,))

def compute_cart_hash(p: dict, c: dict) -> str:
    """SHA-256 of canonical JSON covering items, address, avoid, max_total, profile budget, diet, allergens, and city."""
    canonical = json.dumps(
        {
            "items": {k: c["items"][k] for k in sorted(c.get("items") or {})},
            "address": p.get("address") or "",
            "avoid": sorted(c.get("avoid") or []),
            "max_total": c.get("max_total"),
            "budget": p.get("budget"),
            "diet": p.get("diet"),
            "allergens": sorted(p.get("allergens") or []),
            "city": p.get("city"),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def preflight_report(p: dict, c: dict) -> dict:
    """Evaluate allergens, diet, open status, and budget checks with pass/fail and reasons."""
    user_avoid = set(p.get("allergens") or []) | set(c.get("avoid") or [])
    allergen_fails, diet_fails, open_fails = [], [], []
    subtotal = 0
    for i, q in (c.get("items") or {}).items():
        d = D[i]
        r = R[d["restaurant_id"]]
        subtotal += int(d["price"]) * int(q)
        raw_al = d.get("allergens")
        if raw_al is None or not d.get("allergens_known", True):
            if user_avoid:
                allergen_fails.append(f"{d['name']}: allergen information unavailable")
        else:
            hit = sorted(user_avoid & set(raw_al))
            if hit:
                allergen_fails.append(f"{d['name']}: contains allergen {', '.join(hit)}")
        if d["veg_type"] not in DIETS[p["diet"]] or (p["diet"] == "jain" and not d.get("jain_friendly")):
            diet_fails.append(f"{d['name']}: violates {p['diet']} diet")
        if r["city"] != p["city"]:
            open_fails.append(f"{d['name']}: restaurant is in {r['city']}, not {p['city']}")
        elif not is_open(r):
            open_fails.append(f"{d['name']}: restaurant is closed (open hours: {r['open_hours']})")

    delivery_fee = 0
    platform_fee = 0
    total = subtotal + delivery_fee + platform_fee
    if c.get("max_total") is not None and total > c["max_total"]:
        budget_check = {"passed": False, "reason": f"Total ₹{total} exceeds the ₹{c['max_total']} limit for this order"}
    elif total > p["budget"]:
        budget_check = {"passed": True, "reason": f"Warning: Total ₹{total} exceeds default budget ₹{p['budget']} by ₹{total - p['budget']}"}
    else:
        budget_check = {"passed": True, "reason": "Within budget"}

    checks = {
        "allergens": {"passed": not allergen_fails, "reason": "; ".join(allergen_fails) if allergen_fails else "No avoided allergens found"},
        "diet": {"passed": not diet_fails, "reason": "; ".join(diet_fails) if diet_fails else f"Matches {p['diet']} diet"},
        "budget": budget_check,
        "open": {"passed": not open_fails, "reason": "; ".join(open_fails) if open_fails else f"Restaurant is open and delivers to {p['city']}"},
    }
    return {
        "cart_hash": compute_cart_hash(p, c),
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "platform_fee": platform_fee,
        "total": total,
        "checks": checks,
        "all_passed": all(ch["passed"] for ch in checks.values()),
    }


def check(p, c):
    if not c["items"]:
        raise TwiggyError("EMPTY_CART", "Cart is empty", "Search for dishes and add one with add_to_cart")
    report = preflight_report(p, c)
    checks = report["checks"]
    if not checks["allergens"]["passed"]:
        raise TwiggyError("ALLERGEN_BLOCKED", checks["allergens"]["reason"], "Search for safe dishes matching your profile", checks=checks)
    if not checks["diet"]["passed"]:
        raise TwiggyError("DIET_VIOLATION", checks["diet"]["reason"], "Search for safe dishes matching your profile", checks=checks)
    if not checks["open"]["passed"]:
        code = "CITY_MISMATCH" if "not " in checks["open"]["reason"] else "RESTAURANT_CLOSED"
        next_step = "Search for open restaurants" if code == "RESTAURANT_CLOSED" else "Search for safe dishes matching your profile"
        raise TwiggyError(code, checks["open"]["reason"], next_step, checks=checks)
    if not checks["budget"]["passed"]:
        raise TwiggyError("BUDGET_EXCEEDED", checks["budget"]["reason"], "Remove an item, lower quantity, or raise max_total", checks=checks)
    return report["total"]

def add(uid, dish_id, quantity=1, replace=False, avoid_allergens=None, max_total=None):
    p, c = load(uid)
    if replace: c.update(items={}, max_total=None)
    c["avoid"] = sorted(set(c["avoid"]) | allergens(avoid_allergens))
    if max_total is not None:
        if isinstance(max_total, bool) or int(max_total) <= 0:
            raise TwiggyError("INVALID_MAX_TOTAL", "max_total must be a positive amount in rupees", "Pass a positive integer for max_total")
        c["max_total"] = int(max_total)
    if dish_id not in D:
        raise TwiggyError("UNKNOWN_DISH", f"Unknown dish '{dish_id}'", "Search for dishes with search_restaurants or get_menu")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or not 0 <= quantity <= 50:
        raise TwiggyError("INVALID_QUANTITY", "quantity must be an integer from 0 to 50", "Pass a whole number between 0 and 50")
    if quantity == 0: c["items"].pop(dish_id, None)
    else:
        if any(D[i]["restaurant_id"] != D[dish_id]["restaurant_id"] for i in c["items"]):
            raise TwiggyError("MULTIPLE_RESTAURANTS", "Cart has another restaurant's dishes",
                              "Ask the user, then use replace=true to switch restaurants")
        c["items"][dish_id] = quantity
    if c["items"]: check(p, c)
    save(uid, c)
    clear_confirmations(uid)
    return view(uid)

def confirmation(uid, snapshot, chat_id=None):
    cid = secrets.token_urlsafe(12)
    with db:
        db.execute("DELETE FROM confirmations WHERE user_id=?", (uid,))
        db.execute("INSERT INTO confirmations(id,user_id,snapshot,chat_id,expires) VALUES(?,?,?,?,?)", (cid, uid, json.dumps(snapshot), chat_id, time.time() + 300))
    return cid

def bind_confirmation_chat(uid, cid, chat_id):
    if not cid or not chat_id:
        return
    with db:
        db.execute("UPDATE confirmations SET chat_id=? WHERE id=? AND user_id=?", (chat_id, cid, uid))

def _require_onboarding_complete(uid: int) -> None:
    if not get_profile(uid).get("onboarding_complete", True):
        raise TwiggyError(
            "PROFILE_NOT_CONFIRMED",
            "Please confirm your city, diet, and allergens before ordering.",
            "Open /profile?onboarding=1 to confirm your profile.",
        )


def preview(uid, chat_id=None):
    _require_onboarding_complete(uid)
    p, c = load(uid)
    try:
        total = check(p, c)
    except Exception:
        clear_confirmations(uid)
        raise
    report = preflight_report(p, c)
    v = view(uid)
    exp_ts = time.time() + 300
    cid = confirmation(
        uid,
        {"items": c["items"], "cart_hash": report["cart_hash"], "total": total, "second": False},
        chat_id=chat_id,
    )
    budget_warning = (
        f"Total ₹{total} exceeds your ₹{p['budget']} budget by ₹{total - p['budget']}"
        if v["over_budget"] else None
    )
    return {
        **v,
        "confirmation_id": cid,
        "needs_second_confirmation": total > 2000,
        "subtotal": report["subtotal"],
        "delivery_fee": report["delivery_fee"],
        "platform_fee": report["platform_fee"],
        "total": report["total"],
        "cart_hash": report["cart_hash"],
        "checks": report["checks"],
        "all_passed": report["all_passed"],
        "delivery_address": p.get("address") or f"{p['city']} centre",
        "expires_at": datetime.fromtimestamp(exp_ts, timezone(timedelta(hours=5, minutes=30))).isoformat(),
        "expires_in_seconds": 300,
        "budget_warning": budget_warning,
    }

def approve_high_value(uid: int, confirmation_id: str) -> dict:
    """Mark a >₹2,000 second confirmation as approved from a signed-in web session."""
    if not confirmation_id or not str(confirmation_id).strip():
        raise TwiggyError("CONFIRMATION_REQUIRED", "confirmation_id is required", "Preview the order first")
    row = db.execute(
        "SELECT snapshot FROM confirmations WHERE id=? AND user_id=? AND expires>?",
        (confirmation_id, uid, time.time()),
    ).fetchone()
    if not row:
        raise TwiggyError("INVALID_CONFIRMATION", "Invalid or expired confirmation id", "Preview the order again")
    snap = json.loads(row[0])
    if not snap.get("second"):
        raise TwiggyError("INVALID_CONFIRMATION", "This confirmation does not require high-value approval", "Call place_order directly")
    snap["second_approved"] = True
    with db:
        db.execute("UPDATE confirmations SET snapshot=? WHERE id=? AND user_id=?", (json.dumps(snap), confirmation_id, uid))
    return {"approved": True, "confirmation_id": confirmation_id, "total": snap.get("total")}


def _claim_confirmation(uid, confirmation_id):
    with db:
        row = db.execute(
            "DELETE FROM confirmations WHERE id=? AND user_id=? AND expires>? RETURNING snapshot",
            (confirmation_id, uid, time.time()),
        ).fetchone()
    return row

def place(uid, confirmation_id):
    _require_onboarding_complete(uid)
    if not confirmation_id or not str(confirmation_id).strip():
        raise TwiggyError("CONFIRMATION_REQUIRED", "confirmation_id is required", "Call preview_order first")
    with _user_lock(uid):
        row = _claim_confirmation(uid, confirmation_id)
        if not row:
            raise TwiggyError("INVALID_CONFIRMATION", "Invalid or expired confirmation id", "Call preview_order again")
        snap = json.loads(row[0])
        if snap.get("kind") == "group":
            raise TwiggyError("INVALID_CONFIRMATION", "Group confirmation must be placed via group checkout", "Place the group order from the group page")
        p, c = load(uid)
        total = check(p, c)
        cur_hash = compute_cart_hash(p, c)
        if snap["items"] != c["items"] or snap["total"] != total or (snap.get("cart_hash") and snap["cart_hash"] != cur_hash):
            raise TwiggyError("CART_CHANGED", "Cart or profile changed after preview", "Call preview_order again")
        if total > 2000 and not snap["second"]:
            new = confirmation(uid, {**snap, "second": True, "second_approved": False}, chat_id=snap.get("chat_id"))
            return {"status": "SECOND_CONFIRMATION_REQUIRED", "total": total, "confirmation_id": new,
                    "approval_url": f"/cart?approve={new}",
                    "message": f"Order is ₹{total}, above ₹2,000. Approve it in your Twiggy web cart (or click Approve), then retry place_order."}
        if total > 2000 and snap["second"] and not snap.get("second_approved"):
            # Put the confirmation back so the user can approve it in the web UI without losing the id
            with db:
                db.execute(
                    "INSERT INTO confirmations(id,user_id,snapshot,chat_id,expires) VALUES(?,?,?,?,?)",
                    (confirmation_id, uid, json.dumps(snap), snap.get("chat_id"), time.time() + 300),
                )
            raise TwiggyError(
                "SECOND_APPROVAL_REQUIRED",
                f"Order is ₹{total} (above ₹2,000) and requires web-session approval first.",
                f"Open /cart?approve={confirmation_id} in Twiggy while signed in and click Approve, then retry place_order.",
            )
        oid = "O" + secrets.token_hex(6)
        body_json = json.dumps(view(uid))
        empty_cart_json = json.dumps(empty())
        if db.is_supabase:
            db.execute("INSERT INTO orders(id,user_id,body,placed) VALUES(?,?,?,?)", (oid, uid, body_json, time.time()))
            try:
                save(uid, empty())
            except Exception:
                try:
                    db.execute("DELETE FROM orders WHERE id=? AND user_id=?", (oid, uid))
                except Exception:
                    pass
                raise
        else:
            try:
                with db:
                    db.execute("INSERT INTO orders(id,user_id,body,placed) VALUES(?,?,?,?)", (oid, uid, body_json, time.time()))
                    save(uid, empty())
            except Exception:
                try:
                    with db:
                        db.execute("DELETE FROM orders WHERE id=? AND user_id=?", (oid, uid))
                except Exception:
                    pass
                raise
        return {"status": "PLACED", "order_id": oid, "total": total, "message": "Order placed"}

def track(uid, order_id):
    row = db.execute("SELECT placed,cancelled,body FROM orders WHERE id=? AND user_id=?", (order_id, uid)).fetchone()
    if not row:
        raise TwiggyError("ORDER_NOT_FOUND", "Order not found", "Check the order_id or place a new order")
    age = time.time() - row[0]  # simulator: status derives from elapsed time, survives restarts
    status = "CANCELLED" if row[1] else next(s for t, s in [(90, "DELIVERED"), (60, "OUT_FOR_DELIVERY"),
              (30, "PREPARING"), (15, "ACCEPTED"), (0, "PLACED")] if age >= t)
    return {"order_id": order_id, "status": status, "total": json.loads(row[2])["total"]}

def cancel(uid, order_id):
    st = track(uid, order_id)["status"]
    if st == "CANCELLED":
        raise TwiggyError("ALREADY_CANCELLED", "Order is already cancelled", "Place a new order if needed")
    if st not in ("PLACED", "ACCEPTED"):
        raise TwiggyError("CANCELLATION_NOT_ALLOWED", f"Too late to cancel (order is already {st})",
                          "Cancellation is only allowed while PLACED or ACCEPTED; use track_order for delivery updates")
    with db: db.execute("UPDATE orders SET cancelled=1 WHERE id=?", (order_id,))
    return track(uid, order_id)

def get_profile(uid):
    p, _ = load(uid)
    if db.is_supabase:
        row = db.execute("SELECT email,onboarding_complete,google_sub FROM users WHERE id=?", (uid,)).fetchone()
        has_pw = bool(row[3]) if row else False
    else:
        row = db.execute("SELECT email,onboarding_complete,google_sub,password FROM users WHERE id=?", (uid,)).fetchone()
        has_pw = bool(row[3]) if row else False
    return {
        **p,
        "email": row[0] if row else None,
        "onboarding_complete": bool(row[1]) if row else True,
        "auth_provider": "google" if (row and row[2]) else "password",
        "has_password": has_pw,
    }

def set_password(uid, password):
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters")
    salt = secrets.token_hex(16)
    hashed = salt + ":" + hashlib.scrypt(password.encode(), salt=salt.encode(), n=2**14, r=8, p=1).hex()
    with db:
        db.execute("UPDATE users SET password=? WHERE id=?", (hashed, uid))

def create_session(uid, ttl_seconds=7 * 86400):
    sid = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(24)
    expires = time.time() + ttl_seconds
    with db:
        db.execute("INSERT INTO sessions(id,user_id,csrf_token,expires) VALUES(?,?,?,?)", (sha(sid), uid, csrf, expires))
    return sid, csrf, expires

def get_session(sid):
    if not sid:
        return None
    row = db.execute("SELECT user_id,csrf_token,expires FROM sessions WHERE id=?", (sha(sid),)).fetchone()
    if not row:
        return None
    if row[2] <= time.time():
        with db:
            db.execute("DELETE FROM sessions WHERE id=?", (sha(sid),))
        return None
    return {"user_id": row[0], "csrf_token": row[1], "expires": row[2]}

def delete_session(sid):
    if not sid:
        return
    with db:
        db.execute("DELETE FROM sessions WHERE id=?", (sha(sid),))

def create_oauth_state(state, nonce, code_verifier, ttl_seconds=600):
    with db:
        db.execute("INSERT INTO oauth_states(state,nonce,code_verifier,expires) VALUES(?,?,?,?)",
                   (state, nonce, code_verifier, time.time() + ttl_seconds))

def consume_oauth_state(state):
    if not state:
        return None
    row = db.execute("SELECT nonce,code_verifier,expires FROM oauth_states WHERE state=?", (state,)).fetchone()
    if row:
        with db:
            db.execute("DELETE FROM oauth_states WHERE state=?", (state,))
    if not row or row[2] <= time.time():
        return None
    return {"nonce": row[0], "code_verifier": row[1]}

def find_or_create_google_user(sub, email):
    """Identify Google users strictly by sub. Never auto-link to a password account."""
    if not sub:
        raise ValueError("Missing Google subject identifier")
    existing = db.execute("SELECT id,onboarding_complete FROM users WHERE google_sub=?", (sub,)).fetchone()
    if existing:
        return existing[0], not bool(existing[1])
    if email:
        by_email = db.execute("SELECT id,password,google_sub FROM users WHERE email=?", (email,)).fetchone()
        if by_email and by_email[1] and not by_email[2]:
            raise ValueError("An account with this email already exists using a password. Please sign in with email and password.")
    local = [r for r in R.values() if r["city"] == "Bengaluru"]
    default_profile = {
        "diet": "veg",
        "allergens": [],
        "city": "Bengaluru",
        "budget": 500,
        "address": None,
        "lat": sum(r["lat"] for r in local) / len(local),
        "lng": sum(r["lng"] for r in local) / len(local),
    }
    token = secrets.token_urlsafe(32)
    expires = time.time() + TOKEN_TTL_SECONDS
    with db:
        db.execute(
            "INSERT INTO users(email,password,token,token_expires,google_sub,onboarding_complete,profile,cart) VALUES(?,?,?,?,?,?,?,?)",
            (email, None, sha(token), expires, sub, 0, json.dumps(default_profile), json.dumps(empty())),
        )
    uid = db.execute("SELECT id,onboarding_complete FROM users WHERE google_sub=?", (sub,)).fetchone()[0]
    return uid, True

def rotate_mcp_token(uid, ttl_seconds=None):
    """Issue a fresh MCP bearer token for a user."""
    token = secrets.token_urlsafe(32)
    expires = time.time() + (TOKEN_TTL_SECONDS if ttl_seconds is None else ttl_seconds)
    with db:
        db.execute("UPDATE users SET token=?,token_expires=? WHERE id=?", (sha(token), expires, uid))
    return token

def update_profile(uid, updates):
    p, c = load(uid)
    if "diet" in updates and updates["diet"] is not None:
        if updates["diet"] not in DIETS: raise ValueError("diet must be veg, jain, eggetarian or nonveg")
        p["diet"] = updates["diet"]
    if "allergens" in updates and updates["allergens"] is not None:
        p["allergens"] = sorted(allergens(updates["allergens"]))
    if "city" in updates and updates["city"]:
        cities = {r["city"].lower(): r["city"] for r in R.values()}
        city = cities.get(str(updates["city"]).lower())
        if not city: raise ValueError(f"city must be one of {sorted(cities.values())}")
        city_changed = city != p["city"]
        p["city"] = city
        if "lat" in updates or "lng" in updates or city_changed:
            la, lo, src = _resolve_city_coords(p["city"], updates.get("lat"), updates.get("lng"), bool(updates.get("exact_gps")))
            p["lat"], p["lng"], p["eta_location_source"] = la, lo, src
    elif "lat" in updates or "lng" in updates:
        la, lo, src = _resolve_city_coords(p["city"], updates.get("lat"), updates.get("lng"), bool(updates.get("exact_gps")))
        p["lat"], p["lng"], p["eta_location_source"] = la, lo, src
    if "budget" in updates and updates["budget"] is not None:
        b = int(updates["budget"])
        if b <= 0: raise ValueError("budget must be positive")
        p["budget"] = b
    if "address" in updates:
        p["address"] = updates["address"]
    if updates.get("password"):
        set_password(uid, updates["password"])
    with db:
        db.execute("UPDATE users SET profile=?,onboarding_complete=1 WHERE id=?", (json.dumps(p), uid))
    clear_confirmations(uid)
    return get_profile(uid)

def _distance_km(lat1, lng1, lat2, lng2):
    la, lo, lb, lp = map(math.radians, (lat1, lng1, lat2, lng2))
    h = math.sin((lb - la) / 2) ** 2 + math.cos(la) * math.cos(lb) * math.sin((lp - lo) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))

def _city_coords(city_name):
    local = [r for r in R.values() if r["city"].lower() == str(city_name or "").lower()]
    if not local:
        return None
    return (sum(r["lat"] for r in local) / len(local), sum(r["lng"] for r in local) / len(local))

def restaurant_summary(p, r, origin=None):  # description deliberately omitted (prompt injection)
    ref = origin or ({"lat": p["lat"], "lng": p["lng"]} if p else None)
    approx_prep = AVG_PREP.get(r["id"], 15)
    if ref:
        _validate_coords(ref["lat"], ref["lng"])
        travel, dist = travel_minutes_between(ref["lat"], ref["lng"], r["lat"], r["lng"])
    else:
        travel, dist = 10, None
    return {
        "restaurant_id": r["id"], "name": r["name"], "city": r["city"], "cuisine": r["cuisine"],
        "rating": r["rating"], "open_hours": r["open_hours"], "is_open_now": is_open(r),
        "price_band": r["price_band"], "prep_minutes": approx_prep, "travel_minutes": travel,
        "eta_minutes": round(approx_prep + travel), "distance_km": dist,
    }

def list_restaurants(uid=None, city=None, cuisine=None, query=None, open_only=False, min_rating=None,
                     max_eta=None, max_price=None, veg_only=False, user_city=None, lat=None, lng=None):
    p = load(uid)[0] if uid else None
    # Determine origin for location-based ordering
    origin = None
    ref_city = user_city or (p["city"] if p else None)
    if lat is not None and lng is not None:
        origin = {"lat": float(lat), "lng": float(lng)}
    elif user_city and (coords := _city_coords(user_city)):
        origin = {"lat": coords[0], "lng": coords[1]}
    elif p:
        origin = {"lat": p["lat"], "lng": p["lng"]}

    filter_city = None
    if city and city.lower() != "all":
        filter_city = city.lower()

    out = []
    for r in R.values():
        if filter_city and r["city"].lower() != filter_city: continue
        if cuisine and cuisine.lower() != "all" and r["cuisine"].lower() != cuisine.lower(): continue
        if query and query.lower() not in f"{r['name']} {r['cuisine']} {r['city']}".lower(): continue
        if min_rating is not None and r["rating"] < min_rating: continue
        if veg_only or max_price is not None:
            r_dishes = [d for d in D.values() if d["restaurant_id"] == r["id"]]
            if not any((not veg_only or d["veg_type"] == "veg") and (max_price is None or d["price"] <= max_price) for d in r_dishes):
                continue
        s = restaurant_summary(p, r, origin=origin)
        if open_only and not s["is_open_now"]: continue
        if max_eta is not None and s["eta_minutes"] > max_eta: continue
        out.append(s)

    if origin is not None or ref_city:
        ref_city_low = (ref_city or "").lower()
        return sorted(
            out,
            key=lambda x: (
                -int(x["is_open_now"]),
                0 if (ref_city_low and x["city"].lower() == ref_city_low) else 1,
                x["distance_km"] if x["distance_km"] is not None else 99999,
                -x["rating"],
            ),
        )
    return sorted(out, key=lambda x: (-int(x["is_open_now"]), -x["rating"], x["eta_minutes"]))

def get_restaurant_menu(uid, restaurant_id, include_unsafe=False, lat=None, lng=None, sort_by="eta_rating"):
    if restaurant_id not in R: raise ValueError("Unknown restaurant")
    p, c = load(uid)
    origin = None
    if lat is not None and lng is not None:
        _validate_coords(lat, lng)
        origin = {"lat": float(lat), "lng": float(lng)}
    r = R[restaurant_id]
    dishes_out = []
    for d in D.values():
        if d["restaurant_id"] != restaurant_id: continue
        why = problem(p, d, c["avoid"])
        if why and not include_unsafe: continue
        entry = {**dish(p, d, origin=origin), "veg_type": d["veg_type"], "jain_friendly": d["jain_friendly"],
                 "safe": why is None, "unsafe_reason": why}
        dishes_out.append(entry)
    key_fn = (lambda x: (-x["rating"], x["eta_minutes"], x["price"])) if sort_by == "rating_eta" else (lambda x: (x["eta_minutes"], -x["rating"], x["price"]))
    return {"restaurant": restaurant_summary(p, r, origin=origin), "dishes": sorted(dishes_out, key=key_fn)}

def list_all_dishes(uid=None, city=None, cuisine=None, query=None, open_only=False, veg_only=False,
                    max_price=None, min_rating=None, max_eta=None, user_city=None, lat=None, lng=None,
                    offset=0, limit=24, sort_by="eta_rating"):
    p, c = load(uid) if uid else (None, {"avoid": []})
    origin = None
    ref_city = user_city or (p["city"] if p else None)
    if lat is not None and lng is not None:
        _validate_coords(lat, lng)
        origin = {"lat": float(lat), "lng": float(lng)}
    elif user_city and (coords := _city_coords(user_city)):
        origin = {"lat": coords[0], "lng": coords[1]}
    elif p:
        origin = {"lat": p["lat"], "lng": p["lng"]}

    filter_city = city.lower() if city and city.lower() != "all" else None
    out = []
    for d in D.values():
        r = R[d["restaurant_id"]]
        if filter_city and r["city"].lower() != filter_city: continue
        if cuisine and cuisine.lower() != "all" and r["cuisine"].lower() != cuisine.lower(): continue
        if query and query.lower() not in f"{d['name']} {r['name']} {r['cuisine']} {r['city']}".lower(): continue
        if veg_only and d["veg_type"] != "veg": continue
        if max_price is not None and d["price"] > max_price: continue
        if min_rating is not None and d["rating"] < min_rating: continue
        open_now = is_open(r)
        if open_only and not open_now: continue

        if origin:
            travel, dist = travel_minutes_between(origin["lat"], origin["lng"], r["lat"], r["lng"])
        else:
            travel, dist = 10, None
        eta_min = round(d["prep_minutes"] + travel)
        if max_eta is not None and eta_min > max_eta: continue
        why = problem(p, d, c["avoid"]) if p else (None if open_now else f"restaurant is closed (open hours: {r['open_hours']})")
        out.append({
            "dish_id": d["id"], "name": d["name"], "restaurant_id": r["id"], "restaurant": r["name"],
            "city": r["city"], "cuisine": r["cuisine"], "price": d["price"], "spice_level": d["spice_level"],
            "allergens": d["allergens"], "rating": d["rating"], "veg_type": d["veg_type"],
            "jain_friendly": d["jain_friendly"], "is_open_now": open_now,
            "prep_minutes": d["prep_minutes"], "travel_minutes": travel,
            "eta_minutes": round(d["prep_minutes"] + travel), "distance_km": dist,
            "safe": why is None, "unsafe_reason": why,
        })

    ref_city_low = (ref_city or "").lower()
    if sort_by == "rating_eta":
        out.sort(key=lambda x: (
            -int(x["is_open_now"]),
            0 if (ref_city_low and x["city"].lower() == ref_city_low) else 1,
            -x["rating"],
            x["eta_minutes"],
            x["price"],
        ))
    else:
        out.sort(key=lambda x: (
            -int(x["is_open_now"]),
            0 if (ref_city_low and x["city"].lower() == ref_city_low) else 1,
            x["eta_minutes"],
            -x["rating"],
            x["price"],
        ))
    total = len(out)
    return {"dishes": out[offset:offset + limit], "total": total, "catalog_total": len(D)}

def list_orders(uid):
    rows = db.execute("SELECT id,placed,cancelled,body FROM orders WHERE user_id=? ORDER BY placed DESC LIMIT 20", (uid,)).fetchall()
    out = []
    for oid, placed, cancelled, body_str in rows:
        age = time.time() - placed
        status = "CANCELLED" if cancelled else next(
            s for t, s in [(90, "DELIVERED"), (60, "OUT_FOR_DELIVERY"), (30, "PREPARING"), (15, "ACCEPTED"), (0, "PLACED")] if age >= t
        )
        body = json.loads(body_str)
        out.append({"order_id": oid, "status": status, "placed_at": placed, "total": body["total"], "items": body.get("items", [])})
    return out

def get_preferences(uid):
    orders = [o for o in list_orders(uid) if o["status"] != "CANCELLED"]
    if not orders:
        return {"order_count": 0, "favorite_restaurants": [], "favorite_dishes": [], "usual_order": []}
    p, c = load(uid)
    rest_counts, dish_counts = {}, {}
    safe_dishes = {}
    for o in orders:
        for it in o.get("items", []):
            did = it.get("dish_id")
            if not did or did not in D:
                continue
            # Recheck current availability (open hours/city), diet, and allergens before suggesting
            if problem(p, D[did], c["avoid"]):
                continue
            rname = R[D[did]["restaurant_id"]]["name"]
            dname = D[did]["name"]
            rest_counts[rname] = rest_counts.get(rname, 0) + 1
            dish_counts[dname] = dish_counts.get(dname, 0) + it.get("quantity", 1)
            safe_dishes[did] = {"dish_id": did, "name": dname, "restaurant": rname, "price": D[did]["price"],
                                "count": safe_dishes.get(did, {}).get("count", 0) + 1}
    fav_r = [k for k, _ in sorted(rest_counts.items(), key=lambda kv: -kv[1])[:3]]
    fav_d = [k for k, _ in sorted(dish_counts.items(), key=lambda kv: -kv[1])[:5]]
    usual = sorted(safe_dishes.values(), key=lambda x: -x["count"])[:3]
    return {"order_count": len(orders), "favorite_restaurants": fav_r, "favorite_dishes": fav_d, "usual_order": usual}


_WEATHER_CACHE: dict[str, tuple[float, dict | None]] = {}


def _city_coords(city: str) -> tuple[float, float] | None:
    pts = [(r["lat"], r["lng"]) for r in R.values() if r["city"].lower() == (city or "").lower()]
    if not pts:
        return None
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def fetch_weather(city: str, timeout: float = 2.0) -> dict | None:
    """Fetch current weather for a city from Open-Meteo (no key). Returns None on timeout/error."""
    key = (city or "").strip().lower()
    now = time.time()
    if key in _WEATHER_CACHE and now - _WEATHER_CACHE[key][0] < 600:
        return _WEATHER_CACHE[key][1]
    coords = _city_coords(city)
    if not coords:
        return None
    try:
        import httpx
        resp = httpx.get(
            "https://api.open-meteo.com/v1/forecast",
            params={"latitude": round(coords[0], 4), "longitude": round(coords[1], 4), "current": "temperature_2m,weather_code"},
            timeout=timeout,
        )
        resp.raise_for_status()
        cur = resp.json().get("current") or {}
        temp = float(cur["temperature_2m"])
        code = int(cur.get("weather_code", 0))
        if code >= 51:
            cond = "Rainy"
        elif code in (2, 3, 45, 48):
            cond = "Cloudy"
        elif temp >= 32:
            cond = "Warm"
        elif temp <= 20:
            cond = "Cool"
        else:
            cond = "Pleasant"
        data = {"temp_c": round(temp), "weather_code": code, "condition": cond}
        _WEATHER_CACHE[key] = (now, data)
        return data
    except Exception:
        return None


def suggest_now(uid: int | None, city: str | None = None, timeout: float = 2.0) -> dict:
    """Time-of-day and weather-aware suggestions using only safe, open dishes."""
    from datetime import datetime, timedelta, timezone
    p = load(uid)[0] if uid is not None else {"city": city or "Bengaluru", "diet": "nonveg", "allergens": []}
    target_city = city or p["city"]
    hour = datetime.now(timezone(timedelta(hours=5, minutes=30))).hour
    if 5 <= hour < 11:
        period, time_kw = "Morning", ("idli", "dosa", "poha", "upma", "paratha", "chai", "coffee", "vada")
    elif 11 <= hour < 16:
        period, time_kw = "Lunch", ("biryani", "thali", "rice", "curry", "paneer", "dal", "roti", "bowl")
    elif 16 <= hour < 19:
        period, time_kw = "Evening", ("chaat", "samosa", "pakora", "chai", "momos", "dosa", "sandwich", "rolls")
    else:
        period, time_kw = "Dinner", ("biryani", "curry", "tandoori", "paneer", "noodles", "tikka", "kebab")

    weather = fetch_weather(target_city, timeout=timeout)
    if weather:
        cond = weather["condition"]
        if cond == "Rainy":
            weather_kw = ("chai", "pakora", "samosa", "soup", "noodles", "biryani", "masala")
        elif cond == "Warm":
            weather_kw = ("lassi", "salad", "curd", "idli", "dosa", "chaat", "juice")
        elif cond == "Cool":
            weather_kw = ("soup", "biryani", "curry", "tandoori", "masala", "chai", "tikka")
        else:
            weather_kw = ()
        overall_reason = f"{period} picks · {cond} {weather['temp_c']}°C in {target_city}"
    else:
        weather_kw = ()
        overall_reason = f"{period} picks in {target_city}"

    if uid is not None:
        candidates = search(uid, limit=30)
    else:
        candidates = [
            d for d in list_all_dishes(city=target_city, open_only=True, limit=30)["dishes"]
            if d.get("is_open_now")
        ]

    def _score(d: dict) -> tuple[int, float, int]:
        text = f"{d['name']} {d.get('cuisine', '')} {d.get('category', '')}".lower()
        w_hits = sum(1 for k in weather_kw if k in text)
        t_hits = sum(1 for k in time_kw if k in text)
        return (w_hits * 2 + t_hits, float(d.get("rating", 0)), -int(d.get("eta_minutes", 60)))

    ranked = sorted(candidates, key=_score, reverse=True)[:4]
    dishes_out = []
    for d in ranked:
        dishes_out.append({**d, "reason": overall_reason})
    return {"period": period, "city": target_city, "weather": weather, "reason": overall_reason, "dishes": dishes_out}


# ---- Group orders (expiring share link, per-person diet/allergen checks, host-only checkout) ----
_GROUP_LOCKS: dict[str, threading.Lock] = {}


def _group_lock(gid: str) -> threading.Lock:
    with _LOCKS_GUARD:
        return _GROUP_LOCKS.setdefault(gid, threading.Lock())


def _validate_group_items(rid: str, items: list[dict]) -> int:
    if not is_open(R[rid]):
        raise TwiggyError("RESTAURANT_CLOSED", f"{R[rid]['name']} is closed right now.", "Pick an open restaurant.")
    total = 0
    for it in items:
        did = it["dish_id"]
        if did not in D or D[did]["restaurant_id"] != rid:
            raise TwiggyError("WRONG_RESTAURANT", "Dish does not belong to the group's restaurant.", "Start a new group order.")
        d = D[did]
        norm_al = sorted(allergens(it.get("allergens") or []))
        if norm_al and not d.get("allergens_known", True):
            raise TwiggyError("ALLERGEN_UNKNOWN", f"{d['name']} has incomplete allergen data.", "Remove that dish and pick a verified one.")
        person_profile = {"diet": it.get("diet", "nonveg"), "allergens": norm_al, "city": R[rid]["city"]}
        if err := problem(person_profile, d, ()):
            raise TwiggyError("RULE_BLOCKED", f"{d['name']} is blocked for {it.get('member_name', 'guest')}: {err}.", "Remove the unsafe dish.")
        total += int(d["price"]) * int(it["quantity"])
    return total


def _load_group(gid: str) -> tuple[int, str, list[dict], float, int]:
    row = db.execute("SELECT host_user_id,restaurant_id,items,expires,closed FROM group_orders WHERE id=?", (gid,)).fetchone()
    if not row:
        raise TwiggyError("GROUP_NOT_FOUND", "Group order not found.", "Ask the host for a valid group link.")
    host_uid, rid, items_s, exp, closed = row
    if time.time() > float(exp):
        raise TwiggyError("GROUP_EXPIRED", "This group order link has expired.", "Ask the host to create a new group link.")
    return int(host_uid), rid, json.loads(items_s or "[]"), float(exp), int(closed or 0)


def create_group_order(uid: int, restaurant_id: str, expires_in: int = 3600) -> dict:
    p, _ = load(uid)
    if restaurant_id not in R:
        raise TwiggyError("UNKNOWN_RESTAURANT", f"Unknown restaurant '{restaurant_id}'.", "Pick an open restaurant.")
    r = R[restaurant_id]
    if r["city"] != p["city"]:
        raise TwiggyError("WRONG_CITY", f"{r['name']} is in {r['city']}, not {p['city']}.", f"Pick a restaurant in {p['city']}.")
    if not is_open(r):
        raise TwiggyError("RESTAURANT_CLOSED", f"{r['name']} is closed right now.", "Pick an open restaurant.")
    gid = secrets.token_urlsafe(24)
    exp = time.time() + max(60, int(expires_in))
    with db:
        db.execute(
            "INSERT INTO group_orders(id,host_user_id,restaurant_id,items,expires,closed) VALUES(?,?,?,?,?,0)",
            (gid, uid, restaurant_id, "[]", exp),
        )
    return get_group_order(gid, caller_uid=uid)


def get_group_order(gid: str, caller_uid: int | None = None) -> dict:
    host_uid, rid, items, exp, closed = _load_group(gid)
    r = R[rid]
    menu = [
        {
            "dish_id": d["id"],
            "name": d["name"],
            "price": d["price"],
            "veg_type": d["veg_type"],
            "jain_friendly": d.get("jain_friendly", False),
            "spice_level": d.get("spice_level", 1),
            "allergens": d["allergens"],
            "prep_minutes": d["prep_minutes"],
        }
        for d in D.values() if d["restaurant_id"] == rid
    ]
    menu.sort(key=lambda x: x["name"])
    # Never expose host_user_id, address, orders, or token to guests
    return {
        "group_id": gid,
        "restaurant_id": rid,
        "restaurant_name": r["name"],
        "cuisine": r["cuisine"],
        "city": r["city"],
        "is_open_now": is_open(r),
        "expires_at": exp,
        "closed": bool(closed),
        "is_host": bool(caller_uid is not None and caller_uid == host_uid),
        "items": items,
        "total": sum(int(it["price"]) * int(it["quantity"]) for it in items),
        "menu": menu,
    }


def add_group_item(gid: str, member_name: str, diet: str, member_allergens: list[str] | None, dish_id: str, quantity: int = 1) -> dict:
    name_clean = (member_name or "").strip()
    if not name_clean:
        raise TwiggyError("INVALID_NAME", "Enter your name before adding items.", "Provide your name.")
    if diet not in DIETS:
        raise TwiggyError("INVALID_DIET", f"Unknown diet '{diet}'.", f"Choose one of {sorted(DIETS)}.")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1 or quantity > 50:
        raise TwiggyError("INVALID_QUANTITY", "Quantity must be an integer between 1 and 50.", "Choose a valid quantity.")
    norm_al = sorted(allergens(member_allergens or []))
    with _group_lock(gid):
        host_uid, rid, items, exp, closed = _load_group(gid)
        if closed:
            raise TwiggyError("GROUP_CLOSED", "This group order has already been placed.", "Start a new group order.")
        if not is_open(R[rid]):
            raise TwiggyError("RESTAURANT_CLOSED", f"{R[rid]['name']} is closed right now.", "Wait until it opens.")
        if dish_id not in D or D[dish_id]["restaurant_id"] != rid:
            raise TwiggyError("WRONG_RESTAURANT", "This dish does not belong to the group's restaurant.", "Pick a dish from this restaurant's menu.")
        d = D[dish_id]
        # Enforce THIS person's diet & allergen rules in code (missing allergen data fails closed for allergic guests)
        if norm_al and not d.get("allergens_known", True):
            raise TwiggyError("ALLERGEN_UNKNOWN", f"{d['name']} has incomplete allergen data.", "Choose a dish with verified allergens.")
        person_profile = {"diet": diet, "allergens": norm_al, "city": R[rid]["city"]}
        if err := problem(person_profile, d, ()):
            raise TwiggyError("RULE_BLOCKED", f"{d['name']} is blocked for {name_clean}: {err}.", "Pick a safe dish for your diet and allergies.")
        updated = False
        for it in items:
            if it["member_name"].lower() == name_clean.lower() and it["dish_id"] == dish_id:
                it["quantity"] = int(it["quantity"]) + quantity
                updated = True
                break
        if not updated:
            items.append({
                "member_name": name_clean,
                "diet": diet,
                "allergens": norm_al,
                "dish_id": dish_id,
                "name": d["name"],
                "price": d["price"],
                "quantity": quantity,
            })
        with db:
            db.execute("UPDATE group_orders SET items=? WHERE id=?", (json.dumps(items), gid))
    return get_group_order(gid)


def preview_group_order(uid: int, gid: str) -> dict:
    _require_onboarding_complete(uid)
    with _group_lock(gid):
        host_uid, rid, items, exp, closed = _load_group(gid)
        if host_uid != uid:
            raise PermissionError("Only the host can preview or place this group order.")
        if closed:
            raise TwiggyError("GROUP_CLOSED", "This group order has already been placed.", "Start a new group order.")
        if not items:
            raise TwiggyError("EMPTY_CART", "No items have been added to the group order yet.", "Add at least one dish first.")
        total = _validate_group_items(rid, items)
        p, _ = load(uid)
        exp_ts = time.time() + 300
        cid = confirmation(uid, {"kind": "group", "group_id": gid, "items": items, "total": total, "second": False})
        preview_items = [
            {**dish(p, D[it["dish_id"]]), "quantity": int(it["quantity"]), "member_name": it["member_name"]}
            for it in items
        ]
        return {
            "group_id": gid,
            "items": preview_items,
            "total": total,
            "confirmation_id": cid,
            "needs_second_confirmation": total > 2000,
            "delivery_address": p.get("address") or f"{p['city']} centre",
            "expires_at": datetime.fromtimestamp(exp_ts, timezone(timedelta(hours=5, minutes=30))).isoformat(),
            "expires_in_seconds": 300,
            "eta_minutes": max((x["eta_minutes"] for x in preview_items), default=0),
        }


def place_group_order(uid: int, gid: str, confirmation_id: str) -> dict:
    _require_onboarding_complete(uid)
    if not confirmation_id or not str(confirmation_id).strip():
        raise TwiggyError("CONFIRMATION_REQUIRED", "confirmation_id is required", "Preview the group order first")
    with _group_lock(gid):
        host_uid, rid, items, exp, closed = _load_group(gid)
        if host_uid != uid:
            raise PermissionError("Only the host can preview or place this group order.")
        if closed:
            raise TwiggyError("GROUP_CLOSED", "This group order has already been placed.", "Check your orders page.")
        if not items:
            raise TwiggyError("EMPTY_CART", "No items in group order.", "Add at least one dish first.")
        total = _validate_group_items(rid, items)
        row = _claim_confirmation(uid, confirmation_id)
        if not row:
            raise TwiggyError("INVALID_CONFIRMATION", "Invalid or expired confirmation id", "Preview the group order again")
        snap = json.loads(row[0])
        if snap.get("kind") != "group" or snap.get("group_id") != gid:
            raise TwiggyError("INVALID_CONFIRMATION", "Confirmation does not belong to this group order", "Preview the group order again")
        if snap.get("items") != items or snap.get("total") != total:
            raise TwiggyError("CART_CHANGED", "Group order changed after preview", "Preview the group order again")
        if total > 2000 and not snap.get("second"):
            new_cid = confirmation(uid, {**snap, "second": True})
            return {
                "status": "SECOND_CONFIRMATION_REQUIRED",
                "total": total,
                "confirmation_id": new_cid,
                "message": f"Group order is ₹{total}, above ₹2,000. Confirm again to place it.",
            }
        p, _ = load(uid)
        oid = "O" + secrets.token_hex(6)
        body = {
            "group_id": gid,
            "items": [{**dish(p, D[it["dish_id"]]), "quantity": int(it["quantity"]), "member_name": it["member_name"]} for it in items],
            "total": total,
        }
        with db:
            db.execute("INSERT INTO orders(id,user_id,body,placed) VALUES(?,?,?,?)", (oid, uid, json.dumps(body), time.time()))
            db.execute("UPDATE group_orders SET closed=1 WHERE id=?", (gid,))
        return {"status": "PLACED", "order_id": oid, "total": total, "message": "Group order placed"}
