"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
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
}

interface AppContextValue {
  user: UserProfile | null;
  loadingUser: boolean;
  city: string;
  setCity: (c: string) => void;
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
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loadingUser, setLoadingUser] = useState(true);
  const [city, setCity] = useState("Bengaluru");
  const [cart, setCart] = useState<CartState>(EMPTY_CART);
  const [mcpConnected, setMcpConnected] = useState(false);
  const [genieOpen, setGenieOpen] = useState(false);
  const [activeOrderId, setActiveOrderId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      role: "assistant",
      text: "Hi! I'm Genie. Tell me what you're craving, your budget, or any allergies — I'll find safe dishes and prepare a cart preview for your confirmation.",
      tools: [],
    },
  ]);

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
      if (u.city) setCity(u.city);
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
