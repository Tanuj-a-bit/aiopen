-- Run this in Supabase Dashboard -> SQL Editor -> New Query

CREATE TABLE IF NOT EXISTS public.users (
  id BIGSERIAL PRIMARY KEY,
  email TEXT UNIQUE,
  password TEXT,
  token TEXT UNIQUE,
  token_expires DOUBLE PRECISION,
  google_sub TEXT UNIQUE,
  onboarding_complete INTEGER NOT NULL DEFAULT 1,
  profile TEXT NOT NULL,
  cart TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS public.sessions (
  id TEXT PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  csrf_token TEXT NOT NULL,
  expires DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS public.oauth_states (
  state TEXT PRIMARY KEY,
  nonce TEXT NOT NULL,
  code_verifier TEXT NOT NULL,
  expires DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS public.email_otps (
  email TEXT PRIMARY KEY,
  otp_hash TEXT NOT NULL,
  payload TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  expires DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS public.confirmations (
  id TEXT PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  snapshot TEXT NOT NULL,
  chat_id TEXT,
  expires DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS public.orders (
  id TEXT PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  body TEXT NOT NULL,
  placed DOUBLE PRECISION NOT NULL,
  cancelled INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS public.mcp_tokens (
  token_hash TEXT PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  kind TEXT NOT NULL DEFAULT 'session',
  expires DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS public.group_orders (
  id TEXT PRIMARY KEY,
  host_user_id BIGINT NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  restaurant_id TEXT NOT NULL,
  items TEXT NOT NULL DEFAULT '[]',
  expires DOUBLE PRECISION NOT NULL,
  closed INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON public.sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_confirmations_user_id ON public.confirmations(user_id);
CREATE INDEX IF NOT EXISTS idx_orders_user_id ON public.orders(user_id);
CREATE INDEX IF NOT EXISTS idx_mcp_tokens_user_id ON public.mcp_tokens(user_id);
CREATE INDEX IF NOT EXISTS idx_group_orders_host_user_id ON public.group_orders(host_user_id);

-- If upgrading an existing users/confirmations table:
ALTER TABLE public.users ADD COLUMN IF NOT EXISTS google_sub TEXT UNIQUE;
ALTER TABLE public.users ADD COLUMN IF NOT EXISTS onboarding_complete INTEGER NOT NULL DEFAULT 1;
ALTER TABLE public.users ADD COLUMN IF NOT EXISTS token_expires DOUBLE PRECISION;
ALTER TABLE public.confirmations ADD COLUMN IF NOT EXISTS chat_id TEXT;

-- Keep Row Level Security enabled; backend uses SUPABASE_SECRET_KEY (service role).
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.group_orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.oauth_states ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.email_otps ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.confirmations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.mcp_tokens ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.group_orders ENABLE ROW LEVEL SECURITY;