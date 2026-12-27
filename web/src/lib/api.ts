export interface UserProfile {
  city: string;
  diet: "veg" | "jain" | "eggetarian" | "nonveg";
  allergens: string[];
  budget: number;
  address?: string | null;
  lat?: number;
  lng?: number;
  eta_location_source?: "gps" | "city_centre";
  email?: string | null;
  onboarding_complete?: boolean;
  auth_provider?: "google" | "password";
  has_password?: boolean;
  preferences?: {
    order_count: number;
    favorite_restaurants: string[];
    favorite_dishes: string[];
    usual_order?: { dish_id: string; name: string; restaurant: string; price: number; count: number }[];
  };
}

export interface DishItem {
  dish_id: string;
  name: string;
  restaurant_id: string;
  restaurant: string;
  cuisine: string;
  price: number;
  spice_level: number;
  allergens: string[];
  rating: number;
  prep_minutes?: number;
  travel_minutes?: number;
  eta_minutes: number;
  veg_type?: string;
  jain_friendly?: boolean;
  quantity?: number;
}

export interface CartState {
  items: DishItem[];
  total: number;
  max_total: number | null;
  avoiding: string[];
  over_budget: boolean;
  eta_minutes: number;
  confirmation_id?: string;
  needs_second_confirmation?: boolean;
}

export interface RestaurantSummary {
  restaurant_id: string;
  name: string;
  city: string;
  cuisine: string;
  rating: number;
  open_hours: string;
  is_open_now: boolean;
  price_band: number;
  prep_minutes?: number;
  travel_minutes?: number;
  eta_minutes: number;
  distance_km?: number | null;
}

export function getCsrfCookie(): string {
  if (typeof document === "undefined") return "";
  const match = document.cookie.match(/(?:^|;\s*)twiggy_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

export async function apiFetch<T = any>(path: string, opts: RequestInit = {}): Promise<T> {
  const method = (opts.method || "GET").toUpperCase();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(opts.headers as Record<string, string> | undefined),
  };
  const csrf = getCsrfCookie();
  if (csrf && ["POST", "PATCH", "PUT", "DELETE"].includes(method)) {
    headers["X-CSRF-Token"] = csrf;
  }
  const res = await fetch(path, {
    ...opts,
    method,
    headers,
    credentials: "include",
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data as T;
}
