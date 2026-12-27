"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Minus, Plus, Trash2, ShieldCheck, ArrowRight } from "lucide-react";
import { apiFetch, CartState } from "@/lib/api";
import { FoodPhoto } from "@/components/FoodPhoto";
import { useApp } from "@/components/AppProvider";

function CartContent() {
  const { user, cart, updateCartQty, clearCart, refreshCart, setActiveOrderId } = useApp();
  const [preview, setPreview] = useState<CartState | null>(null);
  const [error, setError] = useState("");
  const [approvedMsg, setApprovedMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const router = useRouter();
  const searchParams = useSearchParams();
  const approveCid = searchParams.get("approve");

  useEffect(() => {
    if (approveCid && user) {
      setPreview((prev) => prev || { ...cart, confirmation_id: approveCid, needs_second_confirmation: true });
    }
  }, [approveCid, user, cart]);

  const handlePreview = async () => {
    setBusy(true);
    setError("");
    setApprovedMsg("");
    try {
      const p = await apiFetch<CartState>("/api/orders/preview", { method: "POST" });
      setPreview(p);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleApproveHighValue = async (cid: string) => {
    setBusy(true);
    setError("");
    try {
      await apiFetch("/api/orders/approve-high-value", {
        method: "POST",
        body: JSON.stringify({ confirmation_id: cid }),
      });
      setApprovedMsg("High-value order approved. Placing order…");
      await handlePlace(cid);
    } catch (e: any) {
      setError(e.message);
      setBusy(false);
    }
  };

  const handlePlace = async (cid: string) => {
    setBusy(true);
    setError("");
    try {
      const res = await apiFetch<any>("/api/orders", {
        method: "POST",
        body: JSON.stringify({ confirmation_id: cid }),
      });
      if (res.status === "SECOND_CONFIRMATION_REQUIRED") {
        setPreview({ ...cart, confirmation_id: res.confirmation_id, needs_second_confirmation: true });
        return;
      }
      setPreview(null);
      setActiveOrderId(res.order_id);
      await refreshCart();
      router.push("/orders");
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  if (!user) {
    return (
      <div className="mx-auto max-w-xl px-4 py-20 text-center">
        <h1 className="text-2xl font-bold text-ink">Sign in to view your cart</h1>
        <Link href="/login" className="mt-5 inline-block rounded-full bg-brand px-6 py-3 text-sm font-bold text-white">
          Sign in
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6">
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-3xl font-extrabold text-ink">Your cart</h1>
        {cart.items.length > 0 && (
          <button
            onClick={clearCart}
            className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold text-red-600 hover:bg-red-50"
          >
            <Trash2 className="h-3.5 w-3.5" /> Clear cart
          </button>
        )}
      </div>

      {error && (
        <div className="mb-4 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {cart.items.length === 0 ? (
        <div className="rounded-3xl border border-zinc-100 bg-zinc-50 p-12 text-center">
          <p className="text-sm text-muted">Your cart is empty.</p>
          <Link href="/" className="mt-4 inline-block rounded-full bg-brand px-6 py-2.5 text-sm font-bold text-white">
            Browse restaurants
          </Link>
        </div>
      ) : (
        <div className="grid gap-8 md:grid-cols-3">
          <div className="space-y-4 md:col-span-2">
            {cart.items.map((it) => (
              <div
                key={it.dish_id}
                className="flex items-center gap-4 rounded-3xl border border-zinc-100 bg-white p-4 shadow-card"
              >
                <FoodPhoto texts={[it.name, it.cuisine]} alt={it.name} className="h-20 w-20 shrink-0 rounded-2xl" />
                <div className="flex-1">
                  <p className="text-sm font-bold text-ink">{it.name}</p>
                  <p className="text-xs text-muted">
                    {it.restaurant} · ₹{it.price}
                    {it.prep_minutes != null && ` · ${it.prep_minutes}m prep + ${it.travel_minutes ?? 0}m travel`}
                  </p>
                </div>
                <div className="flex items-center gap-2 rounded-full bg-zinc-100 p-1">
                  <button
                    onClick={() => updateCartQty(it.dish_id, (it.quantity || 1) - 1)}
                    className="rounded-full bg-white p-1.5 shadow-sm"
                  >
                    <Minus className="h-3.5 w-3.5" />
                  </button>
                  <span className="w-6 text-center text-xs font-bold">{it.quantity || 1}</span>
                  <button
                    onClick={() => updateCartQty(it.dish_id, (it.quantity || 1) + 1)}
                    className="rounded-full bg-white p-1.5 shadow-sm"
                  >
                    <Plus className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div className="h-fit rounded-3xl border border-zinc-100 bg-white p-6 shadow-card">
            <h2 className="text-base font-bold text-ink">Order summary</h2>
            <div className="mt-4 space-y-2 text-sm">
              <div className="flex justify-between">
                <span className="text-muted">Estimated ETA</span>
                <span className="font-semibold">~{cart.eta_minutes} min</span>
              </div>
              <div className="flex justify-between border-t border-zinc-100 pt-3 text-base font-extrabold">
                <span>Total</span>
                <span>₹{cart.total}</span>
              </div>
            </div>

            {cart.over_budget && (
              <p className="mt-3 rounded-xl bg-amber-50 px-3 py-2 text-xs font-medium text-amber-800">
                Above your default budget of ₹{user.budget}.
              </p>
            )}

            <div className="mt-4 flex items-center gap-2 text-[11px] text-emerald-700">
              <ShieldCheck className="h-4 w-4 shrink-0" />
              All items verified against your diet & allergens.
            </div>

            {!preview?.confirmation_id ? (
              <button
                onClick={handlePreview}
                disabled={busy}
                className="mt-5 inline-flex w-full items-center justify-center gap-2 rounded-full bg-ink px-5 py-3 text-sm font-bold text-white hover:bg-zinc-800 disabled:opacity-50"
              >
                Preview order <ArrowRight className="h-4 w-4" />
              </button>
            ) : (
              <div className="mt-5 space-y-3">
                <div className="rounded-xl bg-brand-soft p-3 text-xs text-ink">
                  <p className="font-bold">Confirmation ready</p>
                  <p className="mt-1 font-mono text-[11px] text-muted">
                    ID: {preview.confirmation_id.slice(0, 12)}…
                  </p>
                  {preview.needs_second_confirmation && (
                    <p className="mt-1 font-semibold text-amber-700">
                      Above ₹2,000: web-session approval is required before placing.
                    </p>
                  )}
                  {approvedMsg && (
                    <p className="mt-1 font-semibold text-emerald-700">{approvedMsg}</p>
                  )}
                </div>
                {preview.needs_second_confirmation ? (
                  <button
                    onClick={() => handleApproveHighValue(preview.confirmation_id!)}
                    disabled={busy}
                    className="w-full rounded-full bg-amber-600 px-5 py-3 text-sm font-bold text-white shadow-float hover:bg-amber-700 disabled:opacity-50"
                  >
                    Approve high-value order (&gt; ₹2,000)
                  </button>
                ) : (
                  <button
                    onClick={() => handlePlace(preview.confirmation_id!)}
                    disabled={busy}
                    className="w-full rounded-full bg-brand px-5 py-3 text-sm font-bold text-white shadow-float hover:bg-brand-dark disabled:opacity-50"
                  >
                    Confirm & place order
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export default function CartPage() {
  return (
    <Suspense fallback={<div className="mx-auto max-w-4xl px-4 py-10 text-sm text-muted">Loading cart…</div>}>
      <CartContent />
    </Suspense>
  );
}
