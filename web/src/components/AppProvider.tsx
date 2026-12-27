"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { apiFetch, CartState, UserProfile } from "@/lib/api";

export interface ToolTrace {
  id: string;
  name: string;
  args: Record<string, any>;
  result?: any;
  error?: string | null;
}

export interface ChatMessage {
  role: "user" | "assistant";
  text: string;
  tools?: ToolTrace[];
  choices?: {
    label: string;
    send: string;
    swap?: boolean;
    dish?: { name: string; restaurant: string; price: number; rating: number; eta_minutes: number };
  }[];
}

export interface Coords {
  lat: number;
  lng: number;
}

export type LocationStatus = "idle" | "requesting" | "granted" | "denied" | "dismissed";

const CITY_CENTERS: { name: string; lat: number; lng: number }[] = [
  { name: "Bengaluru", lat: 12.968, lng: 77.5871 },
  { name: "Chennai", lat: 13.0689, lng: 80.2747 },
  { name: "Delhi", lat: 28.6225, lng: 77.2146 },
  { name: "Hyderabad", lat: 17.3892, lng: 78.4804 },
  { name: "Mumbai", lat: 19.059, lng: 72.8782 },
  { name: "Pune", lat: 18.5116, lng: 73.8745 },
];

function findNearestCity(lat: number, lng: number): string {
  let best = CITY_CENTERS[0];
  let bestDist = Infinity;
  for (const c of CITY_CENTERS) {
    const d = (c.lat - lat) ** 2 + (c.lng - lng) ** 2;
    if (d < bestDist) {
      bestDist = d;
      best = c;
    }
  }
  return best.name;
}

interface AppContextValue {
  user: UserProfile | null;
  loadingUser: boolean;
  city: string;
  setCity: (c: string) => void;
  coords: Coords | null;
  locationStatus: LocationStatus;
  requestLocation: () => void;
  dismissLocationPrompt: () => void;
  cart: CartState;
  mcpConnected: boolean;
  setMcpConnected: (v: boolean) => void;
  genieOpen: boolean;
  setGenieOpen: (v: boolean) => void;
  messages: ChatMessage[];
  setMessages: React.Dispatch<React.SetStateAction<ChatMessage[]>>;
  activeOrderId: string | null;
  setActiveOrderId: (id: string | null) => void;
  refreshUser: () => Promise<void>;
  refreshCart: () => Promise<void>;
  updateCartQty: (dishId: string, quantity: number) => Promise<void>;
  clearCart: () => Promise<void>;
  logout: () => Promise<void>;
}

const EMPTY_CART: CartState = {
  items: [],
  total: 0,
  max_total: null,
  avoiding: [],
  over_budget: false,
  eta_minutes: 0,
};

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loadingUser, setLoadingUser] = useState(true);
  const [city, setCityState] = useState("Bengaluru");
  const [coords, setCoords] = useState<Coords | null>(null);
  const [locationStatus, setLocationStatus] = useState<LocationStatus>("idle");
  const [cart, setCart] = useState<CartState>(EMPTY_CART);
  const [mcpConnected, setMcpConnected] = useState(false);
  const [genieOpen, setGenieOpen] = useState(false);
  const [activeOrderId, setActiveOrderIdState] = useState<string | null>(null);

  const setActiveOrderId = useCallback((id: string | null) => {
    setActiveOrderIdState(id);
    try {
      if (typeof window !== "undefined") {
        if (id) localStorage.setItem("twiggy_active_order_id", id);
        else localStorage.removeItem("twiggy_active_order_id");
      }
    } catch {
      // ignore storage errors
    }
  }, []);
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      role: "assistant",
      text: "Hi! I'm Genie. Tell me what you're craving, your budget, or any allergies — I'll find safe dishes and prepare a cart preview for your confirmation.",
      tools: [],
    },
  ]);

  const setCity = useCallback((c: string) => {
    setCityState(c);
    setCoords(null);
    if (typeof window !== "undefined") {
      localStorage.setItem("twiggy_city", c);
      localStorage.removeItem("twiggy_coords");
    }
  }, []);

  const requestLocation = useCallback(() => {
    if (typeof window === "undefined" || !("geolocation" in navigator)) {
      setLocationStatus("denied");
      return;
    }
    setLocationStatus("requesting");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const nextCoords = { lat: pos.coords.latitude, lng: pos.coords.longitude };
        const nearest = findNearestCity(nextCoords.lat, nextCoords.lng);
        setCoords(nextCoords);
        setCityState(nearest);
        setLocationStatus("granted");
        localStorage.setItem("twiggy_coords", JSON.stringify(nextCoords));
        localStorage.setItem("twiggy_city", nearest);
        localStorage.removeItem("twiggy_loc_dismissed");
        apiFetch("/api/me", {
          method: "PATCH",
          body: JSON.stringify({ lat: nextCoords.lat, lng: nextCoords.lng, exact_gps: true }),
        }).catch(() => {});
      },
      () => {
        setLocationStatus("denied");
      },
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 }
    );
  }, []);

  const dismissLocationPrompt = useCallback(() => {
    setLocationStatus("dismissed");
    if (typeof window !== "undefined") {
      localStorage.setItem("twiggy_loc_dismissed", "1");
    }
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return;
    try {
      const savedOrder = localStorage.getItem("twiggy_active_order_id");
      if (savedOrder) setActiveOrderIdState(savedOrder);
    } catch {
      // ignore storage errors
    }
    const savedCity = localStorage.getItem("twiggy_city");
    if (savedCity) setCityState(savedCity);
    const savedCoords = localStorage.getItem("twiggy_coords");
    if (savedCoords) {
      try {
        const parsed = JSON.parse(savedCoords);
        if (typeof parsed?.lat === "number" && typeof parsed?.lng === "number") {
          setCoords(parsed);
          setLocationStatus("granted");
          return;
        }
      } catch {
        // ignore invalid stored coords
      }
    }
    if (localStorage.getItem("twiggy_loc_dismissed") === "1") {
      setLocationStatus("dismissed");
    }
  }, []);

  const refreshCart = useCallback(async () => {
    try {
      const c = await apiFetch<CartState>("/api/cart");
      setCart(c);
    } catch {
      setCart(EMPTY_CART);
    }
  }, []);

  const refreshUser = useCallback(async () => {
    try {
      const u = await apiFetch<UserProfile>("/api/me");
      setUser(u);
      if (u.city && !localStorage.getItem("twiggy_coords")) setCityState(u.city);
      await refreshCart();
    } catch {
      setUser(null);
      setCart(EMPTY_CART);
    } finally {
      setLoadingUser(false);
    }
  }, [refreshCart]);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  useEffect(() => {
    if (!loadingUser && user && user.onboarding_complete === false && pathname !== "/profile") {
      router.replace("/profile?onboarding=1");
    }
  }, [loadingUser, user, pathname, router]);

  const updateCartQty = useCallback(async (dishId: string, quantity: number) => {
    const c = await apiFetch<CartState>("/api/cart/items", {
      method: "POST",
      body: JSON.stringify({ dish_id: dishId, quantity }),
    });
    setCart(c);
  }, []);

  const clearCart = useCallback(async () => {
    const c = await apiFetch<CartState>("/api/cart", { method: "DELETE" });
    setCart(c);
  }, []);

  const logout = useCallback(async () => {
    await apiFetch("/api/auth/logout", { method: "POST" }).catch(() => {});
    setUser(null);
    setCart(EMPTY_CART);
    setMcpConnected(false);
    setActiveOrderId(null);
  }, []);

  return (
    <AppContext.Provider
      value={{
        user,
        loadingUser,
        city,
        setCity,
        coords,
        locationStatus,
        requestLocation,
        dismissLocationPrompt,
        cart,
        mcpConnected,
        setMcpConnected,
        genieOpen,
        setGenieOpen,
        messages,
        setMessages,
        activeOrderId,
        setActiveOrderId,
        refreshUser,
        refreshCart,
        updateCartQty,
        clearCart,
        logout,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside AppProvider");
  return ctx;
}
