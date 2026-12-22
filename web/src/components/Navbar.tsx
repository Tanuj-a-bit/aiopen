"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ShoppingBag, User, LogOut, ClipboardList, ChevronDown, MapPin } from "lucide-react";
import { useApp } from "./AppProvider";

export function Navbar() {
  const { user, city, coords, locationStatus, requestLocation, cart, logout } = useApp();
  const [menuOpen, setMenuOpen] = useState(false);
  const router = useRouter();
  const itemCount = cart.items.reduce((sum, it) => sum + (it.quantity || 1), 0);

  const handleLogout = async () => {
    setMenuOpen(false);
    await logout();
    router.push("/");
  };

  return (
    <header className="sticky top-0 z-40 border-b border-zinc-100 bg-white/90 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
        <div className="flex items-center gap-6">
          <Link href="/" className="flex items-center gap-2.5">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand text-white shadow-sm">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path d="M4 13a8 8 0 0 1 16 0H4Z" fill="currentColor" />
                <path d="M3 16h18a1 1 0 0 1 0 2H3a1 1 0 0 1 0-2Z" fill="currentColor" />
                <circle cx="12" cy="5" r="2" fill="currentColor" />
              </svg>
            </span>
            <span className="text-lg font-extrabold tracking-tight text-ink">twiggy</span>
          </Link>

          <button
            onClick={requestLocation}
            title="Use my current location to sort nearby restaurants"
            className="hidden items-center gap-1.5 rounded-full bg-zinc-100 px-3 py-1.5 text-xs font-medium text-zinc-700 transition hover:bg-brand-soft hover:text-brand sm:inline-flex"
          >
            <MapPin className="h-3.5 w-3.5 text-brand" />
            {locationStatus === "requesting"
              ? "Locating…"
              : coords
                ? `${city} (GPS)`
                : city}
          </button>
        </div>

        <nav className="flex items-center gap-2 sm:gap-3">
          <Link
            href="/orders"
            className="hidden items-center gap-1.5 rounded-full px-3 py-2 text-sm font-medium text-zinc-700 transition hover:bg-zinc-100 sm:inline-flex"
          >
            <ClipboardList className="h-4 w-4" />
            Orders
          </Link>

          <Link
            href="/cart"
            className="relative inline-flex items-center gap-1.5 rounded-full bg-brand-soft px-3.5 py-2 text-sm font-semibold text-brand transition hover:bg-orange-100"
          >
            <ShoppingBag className="h-4 w-4" />
            <span>Cart</span>
            {itemCount > 0 && (
              <span className="ml-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-brand px-1.5 text-[11px] font-bold text-white">
                {itemCount}
              </span>
            )}
          </Link>

          {user ? (
            <div className="relative">
              <button
                onClick={() => setMenuOpen((o) => !o)}
                className="inline-flex items-center gap-1.5 rounded-full border border-zinc-200 bg-white px-3 py-2 text-sm font-medium text-ink transition hover:border-zinc-300"
              >
                <User className="h-4 w-4 text-zinc-600" />
                <span className="hidden max-w-[120px] truncate sm:inline">
                  {user.email ? user.email.split("@")[0] : `${user.diet}`}
                </span>
                <ChevronDown className="h-3.5 w-3.5 text-zinc-500" />
              </button>

              {menuOpen && (
                <div className="absolute right-0 mt-2 w-56 rounded-2xl border border-zinc-100 bg-white p-1.5 shadow-cardHover">
                  <div className="border-b border-zinc-100 px-3 py-2">
                    <p className="truncate text-xs font-semibold text-ink">{user.email || "Demo account"}</p>
                    <p className="text-[11px] text-muted">
                      {user.city} · {user.diet} · ₹{user.budget}
                    </p>
                  </div>
                  <Link
                    href="/profile"
                    onClick={() => setMenuOpen(false)}
                    className="flex items-center gap-2 rounded-xl px-3 py-2 text-sm text-zinc-700 hover:bg-zinc-50"
                  >
                    <User className="h-4 w-4" /> Profile & guardrails
                  </Link>
                  <Link
                    href="/orders"
                    onClick={() => setMenuOpen(false)}
                    className="flex items-center gap-2 rounded-xl px-3 py-2 text-sm text-zinc-700 hover:bg-zinc-50"
                  >
                    <ClipboardList className="h-4 w-4" /> Order history
                  </Link>
                  <button
                    onClick={handleLogout}
                    className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-left text-sm font-medium text-red-600 hover:bg-red-50"
                  >
                    <LogOut className="h-4 w-4" /> Log out
                  </button>
                </div>
              )}
            </div>
          ) : (
            <Link
              href="/login"
              className="rounded-full bg-ink px-4 py-2 text-sm font-semibold text-white transition hover:bg-zinc-800"
            >
              Sign in
            </Link>
          )}
        </nav>
      </div>
    </header>
  );
}
