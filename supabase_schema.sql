-- Run this in Supabase Dashboard -> SQL Editor -> New Query

CREATE TABLE IF NOT EXISTS public.users (
  id BIGSERIAL PRIMARY KEY,
  email TEXT UNIQUE,
  password TEXT,
  token TEXT UNIQUE,
  profile TEXT NOT NULL,
  cart TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS public.confirmations (
  id TEXT PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  snapshot TEXT NOT NULL,
  expires DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS public.orders (
  id TEXT PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  body TEXT NOT NULL,
  placed DOUBLE PRECISION NOT NULL,
  cancelled INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_confirmations_user_id ON public.confirmations(user_id);
CREATE INDEX IF NOT EXISTS idx_orders_user_id ON public.orders(user_id);

-- Keep Row Level Security enabled; backend uses SUPABASE_SECRET_KEY (service role).
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.confirmations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.orders ENABLE ROW LEVEL SECURITY;
