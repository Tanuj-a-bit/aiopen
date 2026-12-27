import os, sys, time
os.environ["DB_PATH"] = ":memory:"
os.environ["COOKIE_SECURE"] = "0"
sys.path.insert(0, ".")

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient
import auth_oidc, core, server


def _make_rsa_jwk(kid="test-key-1"):
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_jwk = jwt.algorithms.RSAAlgorithm.to_jwk(priv.public_key(), as_dict=True)
    pub_jwk["kid"] = kid
    pub_jwk["alg"] = "RS256"
    pub_jwk["use"] = "sig"
    return priv, {"keys": [pub_jwk]}


def _sign_id_token(priv, *, sub="g-sub-123", email="alice@example.com", aud="client-123",
                   iss="https://accounts.google.com", nonce="n-123", exp_offset=600, kid="test-key-1"):
    now = int(time.time())
    payload = {"sub": sub, "email": email, "aud": aud, "iss": iss, "nonce": nonce, "iat": now, "exp": now + exp_offset}
    return jwt.encode(payload, priv, algorithm="RS256", headers={"kid": kid})


def test_security_headers_present(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.headers.get("x-content-type-options") == "nosniff"
    assert r.headers.get("x-frame-options") == "DENY"
    assert r.headers.get("referrer-policy") == "strict-origin-when-cross-origin"


def test_pkce_and_google_scopes():
    verifier, challenge = auth_oidc.pkce_pair()
    assert len(verifier) >= 43
    assert challenge != verifier
    url = auth_oidc.build_google_auth_url("cid", "http://localhost/cb", "st", "nn", challenge)
    assert "scope=openid+email+profile" in url
    assert "gmail" not in url.lower()
    assert "code_challenge_method=S256" in url


def test_id_token_verification_checks_sig_iss_aud_exp_nonce():
    priv, jwks = _make_rsa_jwk()
    other_priv, _ = _make_rsa_jwk()

    # Valid token passes
    tok = _sign_id_token(priv)
    claims = auth_oidc.verify_id_token(tok, jwks, "client-123", "n-123")
    assert claims["sub"] == "g-sub-123"

    # Bad signature rejected
    with pytest.raises(Exception):
        auth_oidc.verify_id_token(_sign_id_token(other_priv), jwks, "client-123", "n-123")

    # Wrong issuer rejected
    with pytest.raises(ValueError, match="issuer"):
        auth_oidc.verify_id_token(_sign_id_token(priv, iss="https://evil.example"), jwks, "client-123", "n-123")

    # Wrong audience rejected
    with pytest.raises(Exception):
        auth_oidc.verify_id_token(_sign_id_token(priv, aud="other-client"), jwks, "client-123", "n-123")

    # Expired token rejected
    with pytest.raises(Exception):
        auth_oidc.verify_id_token(_sign_id_token(priv, exp_offset=-60), jwks, "client-123", "n-123")

    # Wrong nonce rejected
    with pytest.raises(ValueError, match="nonce"):
        auth_oidc.verify_id_token(_sign_id_token(priv, nonce="wrong"), jwks, "client-123", "n-123")


def test_google_user_by_sub_and_no_auto_link():
    # Create a password account first
    core.make_user({"diet": "veg", "city": "Bengaluru"}, email="linked@example.com", password="password123")
    # Google sign-in with same email must NOT auto-link
    with pytest.raises(ValueError, match="already exists using a password"):
        core.find_or_create_google_user("sub-conflict", "linked@example.com")

    # Fresh Google user is identified by sub and requires onboarding
    uid1, needs_onboard = core.find_or_create_google_user("sub-fresh-1", "fresh@example.com")
    assert needs_onboard is True
    # Returning with same sub finds the same user even if email changes
    uid2, _ = core.find_or_create_google_user("sub-fresh-1", "fresh-renamed@example.com")
    assert uid1 == uid2

    # Google-only account has no password and guides user to Continue with Google
    with pytest.raises(ValueError, match="Continue with Google"):
        core.login("fresh@example.com", "any-password")

    # After setting a password while authenticated, user can log in with email+password to the SAME account
    core.update_profile(uid1, {"city": "Mumbai", "address": "Bandra", "password": "mysecret99"})
    assert core.get_profile(uid1)["has_password"] is True
    tok = core.login("fresh@example.com", "mysecret99")
    assert core.auth(tok) == uid1


def test_oauth_state_single_use_and_expiry(client):
    core.create_oauth_state("st-1", "n-1", "v-1", ttl_seconds=60)
    saved = core.consume_oauth_state("st-1")
    assert saved == {"nonce": "n-1", "code_verifier": "v-1"}
    # Replay rejected
    assert core.consume_oauth_state("st-1") is None

    # Exchange code sets HttpOnly session cookie and is single-use
    uid, needs_onboard = core.find_or_create_google_user("sub-ex-1", "ex@example.com")
    core.create_oauth_state("ex:code-1", str(uid), "1" if needs_onboard else "0", ttl_seconds=60)
    r = client.post("/api/auth/exchange", json={"code": "code-1"})
    assert r.status_code == 200
    assert r.json()["onboarding"] is True
    assert "httponly" in r.headers.get("set-cookie", "").lower()
    # Replay rejected
    assert client.post("/api/auth/exchange", json={"code": "code-1"}).status_code == 400


def test_session_cookie_csrf_and_logout(client, monkeypatch):
    auth_oidc.auth_limiter.reset()
    sent = {}
    def fake_send(to_email, otp, purpose="signup"):
        sent["otp"] = otp
        return True
    monkeypatch.setattr(core, "_send_otp_email", fake_send)
    assert client.post("/api/signup/send-otp", json={
        "email": "sess@example.com",
        "password": "password123",
        "profile": {"diet": "veg", "city": "Bengaluru", "allergens": ["peanut"], "budget": 500},
    }).status_code == 200
    r = client.post("/api/signup/verify-otp", json={"email": "sess@example.com", "otp": sent["otp"]})
    assert r.status_code == 200
    assert "httponly" in r.headers.get("set-cookie", "").lower()
    assert "samesite=lax" in r.headers.get("set-cookie", "").lower()
    csrf = r.json()["csrf_token"]

    # State-changing request WITHOUT CSRF header is rejected
    bad = client.patch("/api/me", json={"budget": 600})
    assert bad.status_code == 401

    # With valid CSRF header it succeeds
    ok = client.patch("/api/me", json={"budget": 600}, headers={"X-CSRF-Token": csrf})
    assert ok.status_code == 200
    assert ok.json()["budget"] == 600

    # Logout revokes session server-side
    lo = client.post("/api/auth/logout")
    assert lo.status_code == 200
    assert client.get("/api/me").status_code == 401


def test_login_rate_limiting(client):
    auth_oidc.auth_limiter.reset()
    statuses = []
    for _ in range(18):
        r = client.post("/api/login", json={"email": "nobody@example.com", "password": "wrong"})
        statuses.append(r.status_code)
    assert 429 in statuses
    auth_oidc.auth_limiter.reset()


def test_rate_limit_ignores_spoofed_xff_and_isolates_vercel_users(client):
    auth_oidc.auth_limiter.reset()
    # 1. Spoofing a different X-Forwarded-For on every request must NOT bypass rate limiting
    statuses = []
    for i in range(18):
        r = client.post(
            "/api/login",
            headers={"X-Forwarded-For": f"203.0.113.{i + 1}"},
            json={"email": "attacker@example.com", "password": "wrong"},
        )
        statuses.append(r.status_code)
    assert 429 in statuses

    # 2. A second user coming from the same proxy IP (e.g. Vercel) must NOT share the first user's limit
    other = client.post(
        "/api/login",
        headers={"X-Forwarded-For": "198.51.100.10"},
        json={"email": "innocent@example.com", "password": "wrong"},
    )
    assert other.status_code == 400
    auth_oidc.auth_limiter.reset()


def test_signup_checks_existing_email_and_otp_verification(client, monkeypatch):
    monkeypatch.setenv("ALLOW_DEMO_OTP", "1")
    monkeypatch.setattr(core, "_send_otp_email", lambda *a: False)
    auth_oidc.auth_limiter.reset()
    # Send OTP for new email
    r = client.post("/api/signup/send-otp", json={
        "email": "OTPUser@Example.com",
        "password": "password123",
        "profile": {"diet": "veg", "city": "Bengaluru", "allergens": [], "budget": 500},
    })
    assert r.status_code == 200
    otp = r.json()["demo_otp"]
    assert len(otp) == 6

    # Wrong OTP fails
    bad = client.post("/api/signup/verify-otp", json={"email": "otpuser@example.com", "otp": "000000"})
    assert bad.status_code == 400

    # Correct OTP creates user and sets HttpOnly session cookie
    ok = client.post("/api/signup/verify-otp", json={"email": "otpuser@example.com", "otp": otp})
    assert ok.status_code == 200
    assert "httponly" in ok.headers.get("set-cookie", "").lower()

    # Re-sending OTP for already-registered email is blocked
    dup = client.post("/api/signup/send-otp", json={
        "email": "otpuser@example.com",
        "password": "password123",
        "profile": {"diet": "veg", "city": "Bengaluru", "allergens": [], "budget": 500},
    })
    assert dup.status_code == 400
    assert "already exists" in dup.json()["error"]


def test_forgot_password_otp_reset_and_session_invalidation(client, monkeypatch):
    sent = {}
    def fake_send(to_email, otp, purpose="signup"):
        sent["otp"] = otp
        return True
    monkeypatch.setattr(core, "_send_otp_email", fake_send)
    auth_oidc.auth_limiter.reset()

    # Unknown email returns the same response without sending mail
    sent_calls = []
    def fake_send_track(email, otp, purpose="signup"):
        sent_calls.append(email)
        return fake_send(email, otp, purpose=purpose)
    monkeypatch.setattr(core, "_send_otp_email", fake_send_track)
    miss = client.post("/api/auth/forgot-password/send-otp", json={"email": "nobody@example.com"})
    assert miss.status_code == 200
    assert miss.json() == {"sent": True, "email": "nobody@example.com", "delivery": "email"}
    assert sent_calls == []

    # Create user and log in to get an existing session
    core.make_user({"diet": "veg", "city": "Bengaluru"}, email="resetme@example.com", password="oldpassword1")
    old_login = client.post("/api/login", json={"email": "resetme@example.com", "password": "oldpassword1"})
    assert old_login.status_code == 200
    old_cookie = old_login.cookies.get(server.SESSION_COOKIE)

    # Request reset OTP
    r = client.post("/api/auth/forgot-password/send-otp", json={"email": "resetme@example.com"})
    assert r.status_code == 200
    assert "demo_otp" not in r.json()
    otp = sent["otp"]
    assert len(otp) == 6

    # Wrong OTP fails
    assert client.post("/api/auth/forgot-password/reset", json={
        "email": "resetme@example.com", "otp": "000000", "password": "newpassword2",
    }).status_code == 400

    # Correct OTP resets password and signs in
    ok = client.post("/api/auth/forgot-password/reset", json={
        "email": "resetme@example.com", "otp": otp, "password": "newpassword2",
    })
    assert ok.status_code == 200
    assert "httponly" in ok.headers.get("set-cookie", "").lower()

    # Old session was invalidated server-side
    assert core.get_session(old_cookie) is None

    # Old password no longer works; new password works
    assert client.post("/api/login", json={"email": "resetme@example.com", "password": "oldpassword1"}).status_code == 400
    assert client.post("/api/login", json={"email": "resetme@example.com", "password": "newpassword2"}).status_code == 200


def test_api_signup_removed_and_demo_otp_disabled_by_default(client, monkeypatch):
    auth_oidc.auth_limiter.reset()
    # /api/signup is no longer available
    gone = client.post("/api/signup", json={
        "email": "direct@example.com", "password": "password123",
        "profile": {"diet": "veg", "city": "Bengaluru"},
    })
    assert gone.status_code in (404, 405)
    assert core.db.execute("SELECT id FROM users WHERE email=?", ("direct@example.com",)).fetchone() is None

    # Signup returns a clear error (and never demo_otp) when ALLOW_DEMO_OTP is off and email fails
    monkeypatch.delenv("ALLOW_DEMO_OTP", raising=False)
    monkeypatch.setattr(core, "_send_otp_email", lambda *a, **kw: False)
    r = client.post("/api/signup/send-otp", json={
        "email": "nodemo@example.com",
        "password": "password123",
        "profile": {"diet": "veg", "city": "Bengaluru"},
    })
    assert r.status_code == 400
    assert "demo_otp" not in r.json()

    # Password reset NEVER returns demo_otp even when ALLOW_DEMO_OTP=1, and returns the same response even if send fails
    monkeypatch.setenv("ALLOW_DEMO_OTP", "1")
    core.make_user({"diet": "veg", "city": "Bengaluru"}, email="resetnodemo@example.com", password="oldpassword1")
    r_reset = client.post("/api/auth/forgot-password/send-otp", json={"email": "resetnodemo@example.com"})
    assert r_reset.status_code == 200
    assert r_reset.json() == {"sent": True, "email": "resetnodemo@example.com", "delivery": "email"}
    assert "demo_otp" not in r_reset.json()


def test_mcp_token_survives_web_login_google_exchange_and_restart_but_revoked_on_reset(client, monkeypatch):
    auth_oidc.auth_limiter.reset()
    sent = {}
    def fake_send(to_email, otp, purpose="signup"):
        sent["otp"] = otp
        return True
    monkeypatch.setattr(core, "_send_otp_email", fake_send)

    # 1. Sign up and get initial MCP token
    assert client.post("/api/signup/send-otp", json={
        "email": "mcplife@example.com",
        "password": "password123",
        "profile": {"diet": "veg", "city": "Bengaluru", "allergens": [], "budget": 500},
    }).status_code == 200
    r_signup = client.post("/api/signup/verify-otp", json={"email": "mcplife@example.com", "otp": sent["otp"]})
    assert r_signup.status_code == 200
    mcp_tok = r_signup.json()["token"]

    mcp_headers = {
        "Authorization": f"Bearer {mcp_tok}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    init_req = {
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "pytest", "version": "1.0"}},
    }
    assert client.post("/mcp", headers=mcp_headers, json=init_req).status_code == 200

    # 2. Web login must NOT revoke mcp_tok
    r_login = client.post("/api/login", json={"email": "mcplife@example.com", "password": "password123"})
    assert r_login.status_code == 200
    assert client.post("/mcp", headers=mcp_headers, json=init_req).status_code == 200

    # 3. Simulated server restart (clear in-memory cache) must NOT break mcp_tok
    server._SESSION_MCP_TOKENS.clear()
    assert client.post("/mcp", headers=mcp_headers, json=init_req).status_code == 200

    # 4. Google OAuth exchange must NOT revoke a Google user's MCP token
    g_uid, _ = core.find_or_create_google_user("sub-mcp-keep", "gkeep@example.com")
    g_mcp_tok = core.rotate_mcp_token(g_uid)
    g_headers = {**mcp_headers, "Authorization": f"Bearer {g_mcp_tok}"}
    assert client.post("/mcp", headers=g_headers, json=init_req).status_code == 200
    core.create_oauth_state("ex:keep-code", str(g_uid), "0", ttl_seconds=60)
    assert client.post("/api/auth/exchange", json={"code": "keep-code"}).status_code == 200
    assert client.post("/mcp", headers=g_headers, json=init_req).status_code == 200

    # 5. Password reset MUST revoke mcp_tok
    assert client.post("/api/auth/forgot-password/send-otp", json={"email": "mcplife@example.com"}).status_code == 200
    assert client.post("/api/auth/forgot-password/reset", json={
        "email": "mcplife@example.com", "otp": sent["otp"], "password": "newpassword99",
    }).status_code == 200
    assert client.post("/mcp", headers=mcp_headers, json=init_req).status_code == 401
