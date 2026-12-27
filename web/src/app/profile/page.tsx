"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { LogOut, KeyRound, ShieldCheck } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/AppProvider";

export default function ProfilePage() {
  const { user, refreshUser, logout, coords, requestLocation } = useApp();
  const router = useRouter();
  const [form, setForm] = useState({
    city: "Bengaluru",
    diet: "veg",
    allergens: "",
    budget: 500,
    address: "",
    password: "",
  });
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  const [mcpToken, setMcpToken] = useState("");

  useEffect(() => {
    if (user) {
      setForm({
        city: user.city,
        diet: user.diet,
        allergens: (user.allergens || []).join(", "),
        budget: user.budget,
        address: user.address || "",
        password: "",
      });
    }
  }, [user]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSaved(false);
    try {
      const allergens = form.allergens.split(",").map((s) => s.trim()).filter(Boolean);
      const payload: Record<string, any> = {
        city: form.city,
        diet: form.diet,
        allergens,
        budget: Number(form.budget) || 500,
        address: form.address,
        ...(coords ? { lat: coords.lat, lng: coords.lng, exact_gps: true } : {}),
      };
      if (form.password.trim()) {
        payload.password = form.password;
      }
      await apiFetch("/api/me", {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      await refreshUser();
      setSaved(true);
    } catch (e: any) {
      setError(e.message);
    }
  };

  const handleRotateToken = async () => {
    try {
      const d = await apiFetch<{ token: string }>("/api/auth/mcp-token", { method: "POST" });
      setMcpToken(d.token);
      navigator.clipboard?.writeText(d.token);
    } catch (e: any) {
      setError(e.message);
    }
  };

  if (!user) {
    return (
      <div className="mx-auto max-w-xl px-4 py-20 text-center">
        <h1 className="text-2xl font-bold text-ink">Sign in to manage your profile</h1>
        <Link href="/login" className="mt-5 inline-block rounded-full bg-brand px-6 py-3 text-sm font-bold text-white">
          Sign in
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl px-4 py-10 sm:px-6">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-extrabold text-ink">Profile & guardrails</h1>
          <p className="mt-1 text-sm text-muted">
            {user.email || "Demo user"} · signed in with {user.auth_provider || "password"}
          </p>
        </div>
        <button
          onClick={async () => {
            await logout();
            router.push("/");
          }}
          className="inline-flex items-center gap-1.5 rounded-full border border-red-200 px-4 py-2 text-xs font-bold text-red-600 hover:bg-red-50"
        >
          <LogOut className="h-3.5 w-3.5" /> Log out
        </button>
      </div>

      {!user.onboarding_complete && (
        <div className="mb-6 rounded-2xl border border-orange-200 bg-brand-soft p-4 text-sm text-ink">
          <p className="font-bold">Welcome to Twiggy!</p>
          <p className="mt-1 text-xs text-zinc-700">
            Please confirm your city, diet, allergens, budget, and delivery address before placing your first order.
          </p>
        </div>
      )}

      {error && (
        <div className="mb-4 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}
      {saved && (
        <div className="mb-4 inline-flex w-full items-center gap-2 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-700">
          <ShieldCheck className="h-4 w-4" /> Profile and guardrails saved.
        </div>
      )}

      <form onSubmit={handleSave} className="space-y-4 rounded-3xl border border-zinc-100 bg-white p-6 shadow-card">
        <div>
          <label className="mb-1 block text-xs font-bold text-zinc-700">City</label>
          <select
            value={form.city}
            onChange={(e) => setForm({ ...form, city: e.target.value })}
            className="w-full rounded-xl border border-zinc-200 bg-zinc-50 px-3 py-2.5 text-sm outline-none focus:border-brand"
          >
            {["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"].map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="mb-1 block text-xs font-bold text-zinc-700">Diet</label>
          <select
            value={form.diet}
            onChange={(e) => setForm({ ...form, diet: e.target.value })}
            className="w-full rounded-xl border border-zinc-200 bg-zinc-50 px-3 py-2.5 text-sm outline-none focus:border-brand"
          >
            <option value="veg">Vegetarian</option>
            <option value="jain">Jain</option>
            <option value="eggetarian">Eggetarian</option>
            <option value="nonveg">Non-Vegetarian</option>
          </select>
        </div>
        <div>
          <label className="mb-1 block text-xs font-bold text-zinc-700">
            Allergens (comma-separated: peanut, dairy, egg, gluten, soy, shellfish, tree_nut)
          </label>
          <input
            value={form.allergens}
            onChange={(e) => setForm({ ...form, allergens: e.target.value })}
            placeholder="peanut, dairy"
            className="w-full rounded-xl border border-zinc-200 bg-zinc-50 px-3 py-2.5 text-sm outline-none focus:border-brand"
          />
        </div>
        <div>
          <label className="mb-1 block text-xs font-bold text-zinc-700">Default budget (₹)</label>
          <input
            type="number"
            value={form.budget}
            onChange={(e) => setForm({ ...form, budget: Number(e.target.value) })}
            className="w-full rounded-xl border border-zinc-200 bg-zinc-50 px-3 py-2.5 text-sm outline-none focus:border-brand"
          />
        </div>
        <div>
          <label className="mb-1 block text-xs font-bold text-zinc-700">Delivery address</label>
          <input
            value={form.address}
            onChange={(e) => setForm({ ...form, address: e.target.value })}
            placeholder="Indiranagar, Bengaluru"
            className="w-full rounded-xl border border-zinc-200 bg-zinc-50 px-3 py-2.5 text-sm outline-none focus:border-brand"
          />
          <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted">
            <span>
              {user.eta_location_source === "gps" || coords
                ? `ETA uses your browser GPS location near ${form.city}.`
                : `ETA uses ${form.city} city centre (typed addresses are not geocoded).`}
            </span>
            <button
              type="button"
              onClick={requestLocation}
              className="font-semibold text-brand hover:underline"
            >
              Use browser GPS location
            </button>
          </div>
        </div>
        {!user.has_password ? (
          <div>
            <label className="mb-1 block text-xs font-bold text-zinc-700">
              Set password (optional, 8+ chars — lets you also sign in with email &amp; password)
            </label>
            <input
              type="password"
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              placeholder="Minimum 8 characters"
              className="w-full rounded-xl border border-zinc-200 bg-zinc-50 px-3 py-2.5 text-sm outline-none focus:border-brand"
            />
          </div>
        ) : (
          <p className="rounded-xl bg-zinc-50 px-3 py-2 text-xs text-muted">
            Password is set — you can sign in with either Google or your email &amp; password.
          </p>
        )}

        <button
          type="submit"
          className="w-full rounded-full bg-brand px-6 py-3 text-sm font-bold text-white shadow-float hover:bg-brand-dark"
        >
          Save preferences
        </button>
      </form>

      <div className="mt-6 rounded-3xl border border-zinc-100 bg-zinc-50 p-6">
        <h2 className="flex items-center gap-2 text-sm font-bold text-ink">
          <KeyRound className="h-4 w-4 text-brand" /> External MCP Bearer Token
        </h2>
        <p className="mt-1 text-xs text-muted">
          Use this separate bearer token to connect Claude Desktop, Cursor, or MCP Inspector to <code>/mcp</code>.
        </p>
        <button
          onClick={handleRotateToken}
          className="mt-4 rounded-full bg-ink px-5 py-2 text-xs font-bold text-white hover:bg-zinc-800"
        >
          Generate & copy MCP token
        </button>
        {mcpToken && (
          <p className="mt-3 break-all rounded-xl bg-white p-3 font-mono text-[11px] text-zinc-700 border border-zinc-200">
            {mcpToken}
          </p>
        )}
      </div>
    </div>
  );
}
