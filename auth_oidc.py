"""Google OpenID Connect (Authorization Code + PKCE) and login rate limiting."""
import base64, hashlib, os, secrets, time
from collections import defaultdict
from urllib.parse import urlencode
import httpx
import jwt

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = {"https://accounts.google.com", "accounts.google.com"}
GOOGLE_SCOPES = "openid email profile"  # Strictly no Gmail or Drive access

_JWKS_CACHE: dict[str, object] = {"keys": None, "expires": 0.0}


def pkce_pair() -> tuple[str, str]:
    """Generate RFC 7636 PKCE code_verifier and S256 code_challenge."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def build_google_auth_url(client_id: str, redirect_uri: str, state: str, nonce: str, code_challenge: str) -> str:
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": GOOGLE_SCOPES,
        "state": state,
        "nonce": nonce,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


async def fetch_google_jwks() -> dict:
    now = time.time()
    if _JWKS_CACHE["keys"] and now < float(_JWKS_CACHE["expires"]):
        return _JWKS_CACHE["keys"]  # type: ignore[return-value]
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.get(GOOGLE_JWKS_URL)
        r.raise_for_status()
        data = r.json()
    _JWKS_CACHE["keys"] = data
    _JWKS_CACHE["expires"] = now + 3600
    return data


def verify_id_token(id_token: str, jwks: dict, client_id: str, expected_nonce: str) -> dict:
    """Verify Google ID token signature (RS256), issuer, audience, expiry, and nonce."""
    header = jwt.get_unverified_header(id_token)
    kid = header.get("kid")
    alg = header.get("alg")
    if alg != "RS256":
        raise ValueError("Unsupported ID token algorithm")
    jwk_match = next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)
    if not jwk_match:
        raise ValueError("Matching JWKS key not found")
    public_key = jwt.algorithms.RSAAlgorithm.from_jwk(jwk_match)
    claims = jwt.decode(
        id_token,
        public_key,
        algorithms=["RS256"],
        audience=client_id,
        options={"require": ["exp", "iat", "iss", "aud", "sub"]},
    )
    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise ValueError("Invalid ID token issuer")
    if not expected_nonce or not secrets.compare_digest(str(claims.get("nonce", "")), expected_nonce):
        raise ValueError("Invalid ID token nonce")
    if not claims.get("sub"):
        raise ValueError("ID token missing sub claim")
    return claims


async def exchange_code_for_tokens(code: str, code_verifier: str, redirect_uri: str) -> dict:
    client_id = os.getenv("GOOGLE_CLIENT_ID", "")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        raise ValueError("Google Sign-In is not configured on the server")
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.post(GOOGLE_TOKEN_URL, data={
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
            "code_verifier": code_verifier,
        })
        if r.status_code != 200:
            raise ValueError("Google token exchange failed")
        return r.json()


class RateLimiter:
    """Sliding-window in-memory rate limiter for auth endpoints."""
    def __init__(self, max_requests: int = 10, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, list[float]] = defaultdict(list)

    def check(self, key: str) -> bool:
        now = time.time()
        cutoff = now - self.window_seconds
        hits = [t for t in self._hits[key] if t > cutoff]
        if len(hits) >= self.max_requests:
            self._hits[key] = hits
            return False
        hits.append(now)
        self._hits[key] = hits
        return True

    def reset(self):
        self._hits.clear()


auth_limiter = RateLimiter(max_requests=15, window_seconds=60)
