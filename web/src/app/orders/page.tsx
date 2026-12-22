"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, Clock } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/AppProvider";

const STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

interface OrderRow {
  order_id: string;
  status: string;
  total: number;
  placed_at: number;
  items: { name: string; quantity: number }[];
}

export default function OrdersPage() {
  const { user, activeOrderId } = useApp();
  const [orders, setOrders] = useState<OrderRow[]>([]);
  const [error, setError] = useState("");

  const load = async () => {
    try {
      const d = await apiFetch<{ orders: OrderRow[] }>("/api/orders");
      setOrders(d.orders || []);
    } catch (e: any) {
      setError(e.message);
    }
  };

  useEffect(() => {
    if (!user) return;
    load();
    const timer = setInterval(load, 4000);
    return () => clearInterval(timer);
  }, [user, activeOrderId]);

  const handleCancel = async (orderId: string) => {
    try {
      await apiFetch(`/api/orders/${orderId}/cancel`, { method: "POST" });
      await load();
    } catch (e: any) {
      setError(e.message);
    }
  };

  if (!user) {
    return (
      <div className="mx-auto max-w-xl px-4 py-20 text-center">
        <h1 className="text-2xl font-bold text-ink">Sign in to track orders</h1>
        <Link href="/login" className="mt-5 inline-block rounded-full bg-brand px-6 py-3 text-sm font-bold text-white">
          Sign in
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6">
      <h1 className="mb-6 text-3xl font-extrabold text-ink">Order tracking</h1>

      {error && (
        <div className="mb-4 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {orders.length === 0 ? (
        <div className="rounded-3xl border border-zinc-100 bg-zinc-50 p-12 text-center">
          <Clock className="mx-auto h-8 w-8 text-zinc-400" />
          <p className="mt-3 text-sm text-muted">No orders yet.</p>
          <Link href="/" className="mt-4 inline-block rounded-full bg-brand px-6 py-2.5 text-sm font-bold text-white">
            Order your first meal
          </Link>
        </div>
      ) : (
        <div className="space-y-5">
          {orders.map((o) => {
            const idx = STEPS.indexOf(o.status);
            const canCancel = o.status === "PLACED" || o.status === "ACCEPTED";
            return (
              <div key={o.order_id} className="rounded-3xl border border-zinc-100 bg-white p-6 shadow-card">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="text-sm font-bold text-ink">Order {o.order_id}</p>
                    <p className="text-xs text-muted">
                      {o.items?.map((i) => `${i.quantity}× ${i.name}`).join(", ")}
                    </p>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="text-sm font-extrabold text-ink">₹{o.total}</span>
                    <span className={`rounded-full px-3 py-1 text-xs font-bold ${o.status === "CANCELLED" ? "bg-red-50 text-red-700" : "bg-emerald-50 text-emerald-700"}`}>
                      {o.status.replaceAll("_", " ")}
                    </span>
                  </div>
                </div>

                {o.status !== "CANCELLED" && (
                  <div className="mt-5 grid grid-cols-5 gap-2">
                    {STEPS.map((s, i) => (
                      <div key={s} className="space-y-1.5">
                        <div className={`h-1.5 rounded-full ${i <= idx ? "bg-brand" : "bg-zinc-200"}`} />
                        <p className={`text-[10px] font-semibold ${i <= idx ? "text-ink" : "text-zinc-400"}`}>
                          {s === "OUT_FOR_DELIVERY" ? "ON THE WAY" : s}
                        </p>
                      </div>
                    ))}
                  </div>
                )}

                {o.status === "DELIVERED" && (
                  <p className="mt-4 inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-700">
                    <CheckCircle2 className="h-4 w-4" /> Delivered!
                  </p>
                )}

                {canCancel && (
                  <button
                    onClick={() => handleCancel(o.order_id)}
                    className="mt-4 rounded-full border border-red-200 px-4 py-1.5 text-xs font-semibold text-red-600 hover:bg-red-50"
                  >
                    Cancel order
                  </button>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
