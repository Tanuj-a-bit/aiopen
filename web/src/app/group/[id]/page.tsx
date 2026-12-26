"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Users, Copy, Check, Plus, ShieldCheck, AlertTriangle, Sparkles } from "lucide-react";
import { apiFetch } from "@/lib/api";

const ALLERGENS = ["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"];
const DIETS = ["veg", "jain", "eggetarian", "nonveg"];

interface GroupMenuDish {
  dish_id: string;
  name: string;
  price: number;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  prep_minutes: number;
}

interface GroupItem {
  member_name: string;
  diet: string;
  allergens: string[];
  dish_id: string;
  name: string;
  price: number;
  quantity: number;
}

interface GroupOrderData {
  group_id: string;
  restaurant_id: string;
  restaurant_name: string;
  cuisine: string;
  city: string;
  is_open_now: boolean;
  expires_at: number;
  closed: boolean;
  is_host: boolean;
  items: GroupItem[];
  total: number;
  menu: GroupMenuDish[];
}

export default function GroupOrderPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [group, setGroup] = useState<GroupOrderData | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [copied, setCopied] = useState(false);

  const [memberName, setMemberName] = useState("");
  const [diet, setDiet] = useState("veg");
  const [selectedAllergens, setSelectedAllergens] = useState<string[]>([]);
  const [addingId, setAddingId] = useState<string | null>(null);

  const [preview, setPreview] = useState<any | null>(null);
  const [placing, setPlacing] = useState(false);

  const fetchGroup = async () => {
    if (!id) return;
    try {
      const data = await apiFetch<GroupOrderData>(`/api/group-orders/${id}`);
      setGroup(data);
      setError("");
    } catch (e: any) {
      setError(e.message || "Could not load group order.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchGroup();
    const timer = setInterval(fetchGroup, 3000);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  const toggleAllergen = (a: string) => {
    setSelectedAllergens((prev) =>
      prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]
    );
  };

  const handleAdd = async (dishId: string) => {
    if (!id) return;
    if (!memberName.trim()) {
      setError("Please enter your name before adding an item.");
      return;
    }
    setAddingId(dishId);
    setError("");
    setPreview(null);
    try {
      const updated = await apiFetch<GroupOrderData>(`/api/group-orders/${id}/items`, {
        method: "POST",
        body: JSON.stringify({
          member_name: memberName.trim(),
          diet,
          allergens: selectedAllergens,
          dish_id: dishId,
          quantity: 1,
        }),
      });
      setGroup(updated);
    } catch (e: any) {
      setError(e.message || "Could not add dish.");
    } finally {
      setAddingId(null);
    }
  };

  const handleCopy = async () => {
    if (typeof window === "undefined") return;
    await navigator.clipboard.writeText(window.location.href);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handlePreview = async () => {
    if (!id) return;
    setError("");
    try {
      const p = await apiFetch<any>(`/api/group-orders/${id}/preview`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      setPreview(p);
    } catch (e: any) {
      setError(e.message || "Could not preview group order.");
    }
  };

  const handlePlace = async () => {
    if (!id || !preview?.confirmation_id || placing) return;
    setPlacing(true);
    setError("");
    try {
      const res = await apiFetch<any>(`/api/group-orders/${id}/place`, {
        method: "POST",
        body: JSON.stringify({ confirmation_id: preview.confirmation_id }),
      });
      if (res.status === "SECOND_CONFIRMATION_REQUIRED") {
        setPreview({
          ...preview,
          confirmation_id: res.confirmation_id,
          second_confirmation_required: true,
        });
      } else if (res.status === "PLACED") {
        router.push("/orders");
      }
    } catch (e: any) {
      setError(e.message || "Could not place group order.");
    } finally {
      setPlacing(false);
    }
  };

  if (loading) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-12">
        <div className="h-40 animate-pulse rounded-3xl bg-zinc-100" />
      </div>
    );
  }

  if (!group) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center">
        <AlertTriangle className="mx-auto h-10 w-10 text-red-500" />
        <h1 className="mt-4 text-2xl font-bold text-ink">Group Order Unavailable</h1>
        <p className="mt-2 text-sm text-muted">{error || "This link may have expired or does not exist."}</p>
        <Link href="/" className="mt-6 inline-block rounded-full bg-brand px-6 py-2.5 text-sm font-bold text-white">
          Back to Twiggy
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4 rounded-3xl border border-zinc-200/80 bg-white p-6 shadow-card">
        <div>
          <div className="flex items-center gap-2 text-xs font-bold text-brand">
            <Users className="h-4 w-4" /> GROUP ORDER · {group.cuisine} · {group.city}
          </div>
          <h1 className="mt-1 text-2xl font-extrabold text-ink">{group.restaurant_name}</h1>
          <p className="mt-1 text-xs text-muted">
            Expires at {new Date(group.expires_at * 1000).toLocaleTimeString()} ·{" "}
            {group.closed ? "Order placed" : "Live updates every 3s"}
          </p>
        </div>
        <button
          type="button"
          onClick={handleCopy}
          className="inline-flex items-center gap-2 rounded-full border border-brand/40 bg-brand-soft px-4 py-2 text-xs font-bold text-brand hover:bg-brand hover:text-white"
        >
          {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
          {copied ? "Link copied!" : "Copy share link"}
        </button>
      </div>

      {error && (
        <div className="mb-6 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-700">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Left: Friend profile + Menu */}
        <div className="space-y-6 lg:col-span-2">
          <div className="rounded-3xl border border-zinc-200/80 bg-white p-5 shadow-card">
            <h2 className="text-base font-bold text-ink">1. Your details (checked in code on every add)</h2>
            <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-semibold text-zinc-600">Your Name</label>
                <input
                  value={memberName}
                  onChange={(e) => setMemberName(e.target.value)}
                  placeholder="e.g. Riya"
                  className="mt-1 w-full rounded-xl border border-zinc-200 px-3 py-2 text-sm outline-none focus:border-brand"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-zinc-600">Diet</label>
                <select
                  value={diet}
                  onChange={(e) => setDiet(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-zinc-200 px-3 py-2 text-sm outline-none focus:border-brand"
                >
                  {DIETS.map((d) => (
                    <option key={d} value={d}>{d}</option>
                  ))}
                </select>
              </div>
            </div>
            <div className="mt-4">
              <span className="block text-xs font-semibold text-zinc-600">Your Allergies</span>
              <div className="mt-2 flex flex-wrap gap-2">
                {ALLERGENS.map((a) => {
                  const on = selectedAllergens.includes(a);
                  return (
                    <button
                      key={a}
                      type="button"
                      onClick={() => toggleAllergen(a)}
                      className={`rounded-full px-3 py-1 text-xs font-semibold transition ${
                        on ? "bg-red-600 text-white" : "border border-zinc-200 bg-zinc-50 text-zinc-700 hover:bg-zinc-100"
                      }`}
                    >
                      {a}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          <div className="rounded-3xl border border-zinc-200/80 bg-white p-5 shadow-card">
            <h2 className="mb-4 text-base font-bold text-ink">2. Menu ({group.menu.length} dishes)</h2>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {group.menu.map((d) => (
                <div key={d.dish_id} className="flex flex-col justify-between rounded-2xl border border-zinc-100 p-3.5">
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-sm font-bold text-ink">{d.name}</p>
                      <span className="shrink-0 text-sm font-bold text-ink">₹{d.price}</span>
                    </div>
                    <p className="mt-1 text-[11px] text-muted">
                      {d.veg_type}{d.jain_friendly ? " · Jain" : ""} · Spice {d.spice_level}/5
                      {d.allergens.length > 0 ? ` · Contains: ${d.allergens.join(", ")}` : ""}
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={group.closed || addingId === d.dish_id}
                    onClick={() => handleAdd(d.dish_id)}
                    className="mt-3 inline-flex w-full items-center justify-center gap-1.5 rounded-full bg-brand px-3 py-1.5 text-xs font-bold text-white hover:brightness-105 disabled:opacity-50"
                  >
                    <Plus className="h-3.5 w-3.5" /> Add for {memberName.trim() || "me"}
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Right: Live group cart + Host checkout */}
        <div className="space-y-4">
          <div className="rounded-3xl border border-zinc-200/80 bg-white p-5 shadow-card">
            <h2 className="flex items-center gap-2 text-base font-bold text-ink">
              <Sparkles className="h-4 w-4 text-brand" /> Group Cart ({group.items.length})
            </h2>
            {group.items.length === 0 ? (
              <p className="mt-3 text-sm text-muted">No items yet. Friends can add dishes from the menu.</p>
            ) : (
              <ul className="mt-4 space-y-2.5">
                {group.items.map((it, idx) => (
                  <li key={`${it.member_name}-${it.dish_id}-${idx}`} className="flex items-center justify-between border-b border-zinc-100 pb-2 text-sm">
                    <div>
                      <p className="font-semibold text-ink">{it.quantity} × {it.name}</p>
                      <p className="text-xs text-muted">Added by {it.member_name} ({it.diet})</p>
                    </div>
                    <span className="font-bold text-ink">₹{it.price * it.quantity}</span>
                  </li>
                ))}
              </ul>
            )}

            <div className="mt-4 flex items-center justify-between border-t border-zinc-200 pt-3 text-sm font-extrabold text-ink">
              <span>Group Total</span>
              <span>₹{group.total}</span>
            </div>

            {group.is_host ? (
              <div className="mt-4 space-y-2">
                {!preview ? (
                  <button
                    type="button"
                    disabled={group.closed || group.items.length === 0}
                    onClick={handlePreview}
                    className="w-full rounded-full bg-brand px-4 py-2.5 text-sm font-bold text-white hover:brightness-105 disabled:opacity-50"
                  >
                    Preview Group Order
                  </button>
                ) : (
                  <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
                    <p className="font-bold">
                      <ShieldCheck className="mr-1 inline h-4 w-4" />
                      Preview ready · Total ₹{preview.total}
                    </p>
                    {preview.second_confirmation_required && (
                      <p className="mt-1 font-semibold text-amber-800">
                        Total is above ₹2,000. Click again to confirm placing this order.
                      </p>
                    )}
                    <button
                      type="button"
                      disabled={placing}
                      onClick={handlePlace}
                      className="mt-2 w-full rounded-full bg-emerald-700 px-4 py-2 text-xs font-bold text-white hover:bg-emerald-800 disabled:opacity-50"
                    >
                      {preview.second_confirmation_required ? "Confirm & Place (> ₹2,000)" : "Place Group Order"}
                    </button>
                  </div>
                )}
              </div>
            ) : (
              <p className="mt-4 rounded-xl bg-zinc-50 px-3 py-2 text-xs text-muted">
                Only the host can preview and place the final order.
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
