"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft, Star, Clock, Flame, Plus, ShieldAlert, Users } from "lucide-react";
import { apiFetch, DishItem, RestaurantSummary } from "@/lib/api";
import { FoodPhoto } from "@/components/FoodPhoto";
import { useApp } from "@/components/AppProvider";

const DISH_PAGE_SIZE = 9;

export default function RestaurantMenuPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { user, coords, updateCartQty } = useApp();
  const [restaurant, setRestaurant] = useState<RestaurantSummary | null>(null);
  const [dishes, setDishes] = useState<(DishItem & { safe?: boolean; unsafe_reason?: string | null })[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [addingId, setAddingId] = useState<string | null>(null);
  const [visibleDishes, setVisibleDishes] = useState<number>(DISH_PAGE_SIZE);
  const [sortBy, setSortBy] = useState<"eta_rating" | "rating_eta">("eta_rating");
  const [startingGroup, setStartingGroup] = useState(false);

  const handleStartGroup = async () => {
    if (!restaurant || startingGroup) return;
    setStartingGroup(true);
    setError("");
    try {
      const g = await apiFetch<{ group_id: string }>("/api/group-orders", {
        method: "POST",
        body: JSON.stringify({ restaurant_id: id }),
      });
      router.push(`/group/${g.group_id}`);
    } catch (e: any) {
      setError(e.message || "Could not start group order.");
    } finally {
      setStartingGroup(false);
    }
  };

  useEffect(() => {
    if (!id) return;
    if (!user) {
      setLoading(false);
      return;
    }
    const qs = new URLSearchParams({ include_unsafe: "true", sort_by: sortBy });
    if (coords) {
      qs.set("lat", String(coords.lat));
      qs.set("lng", String(coords.lng));
    }
    apiFetch<{ restaurant: RestaurantSummary; dishes: (DishItem & { safe?: boolean; unsafe_reason?: string | null })[] }>(
      `/api/restaurants/${id}/menu?${qs.toString()}`
    )
      .then((d) => {
        setRestaurant(d.restaurant);
        setDishes(d.dishes || []);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [id, user, coords, sortBy]);

  const handleAdd = async (dishId: string) => {
    if (!user) return router.push("/login");
    setAddingId(dishId);
    setError("");
    try {
      await updateCartQty(dishId, 1);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setAddingId(null);
    }
  };

  if (!user && !loading) {
    return (
      <div className="mx-auto max-w-2xl px-4 py-20 text-center">
        <ShieldAlert className="mx-auto h-10 w-10 text-brand" />
        <h1 className="mt-4 text-2xl font-bold text-ink">Sign in to view personalized safe menus</h1>
        <p className="mt-2 text-sm text-muted">
          We filter every menu against your diet and allergen profile in real time.
        </p>
        <Link
          href="/login"
          className="mt-6 inline-block rounded-full bg-brand px-6 py-3 text-sm font-bold text-white"
        >
          Sign in
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <Link href="/" className="mb-6 inline-flex items-center gap-1.5 text-sm font-semibold text-zinc-600 hover:text-ink">
        <ArrowLeft className="h-4 w-4" /> Back to restaurants
      </Link>

      {error && (
        <div className="mb-6 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <div className="h-56 animate-pulse rounded-3xl bg-zinc-100" />
      ) : restaurant ? (
        <>
          <div className="mb-8 overflow-hidden rounded-[2rem] border border-zinc-100 bg-white shadow-card md:flex">
            <FoodPhoto
              texts={[restaurant.name, restaurant.cuisine]}
              alt={restaurant.name}
              className="h-52 w-full md:h-auto md:w-80"
              showCredit
            />
            <div className="flex flex-1 flex-col justify-center p-6">
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-full bg-brand-soft px-3 py-1 text-xs font-bold text-brand">
                  {restaurant.cuisine}
                </span>
                <span className={`rounded-full px-3 py-1 text-xs font-bold ${restaurant.is_open_now ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"}`}>
                  {restaurant.is_open_now ? "Open now" : "Closed"}
                </span>
              </div>
              <h1 className="mt-3 text-3xl font-extrabold text-ink">{restaurant.name}</h1>
              <div className="mt-3 flex flex-wrap items-center gap-5 text-sm text-zinc-600">
                <span className="inline-flex items-center gap-1 font-semibold">
                  <Star className="h-4 w-4 fill-emerald-600 text-emerald-600" /> {restaurant.rating}
                </span>
                <span className="inline-flex items-center gap-1 font-semibold">
                  <Clock className="h-4 w-4 text-brand" /> ~{restaurant.eta_minutes} min
                </span>
                <span>{restaurant.open_hours}</span>
              </div>
              {restaurant.is_open_now && user && restaurant.city === user.city && (
                <div className="mt-4">
                  <button
                    type="button"
                    disabled={startingGroup}
                    onClick={handleStartGroup}
                    className="inline-flex items-center gap-2 rounded-full border border-brand/40 bg-brand-soft px-4 py-2 text-xs font-bold text-brand transition hover:bg-brand hover:text-white disabled:opacity-50"
                  >
                    <Users className="h-3.5 w-3.5" />
                    {startingGroup ? "Creating group link…" : "Start Group Order"}
                  </button>
                </div>
              )}
            </div>
          </div>

          {!restaurant.is_open_now && (
            <div className="mb-6 rounded-2xl border border-zinc-200 bg-zinc-50 px-4 py-3 text-sm text-zinc-700">
              <strong>{restaurant.name}</strong> is currently closed (open hours: {restaurant.open_hours}). You can browse the menu below, but ordering is disabled.
            </div>
          )}

          {user && restaurant.city !== user.city && (
            <div className="mb-6 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
              This restaurant is in <strong>{restaurant.city}</strong> and does not deliver to your profile city (<strong>{user.city}</strong>).
            </div>
          )}

          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-xl font-bold text-ink">
              Menu ({dishes.filter((d) => d.safe !== false).length} orderable · {dishes.length} total)
            </h2>
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as "eta_rating" | "rating_eta")}
              aria-label="Sort menu dishes"
              className="rounded-full border border-zinc-200 bg-white px-3.5 py-2 text-xs font-semibold text-zinc-700 outline-none focus:border-brand"
            >
              <option value="eta_rating">Sort: Fastest ETA, then Rating</option>
              <option value="rating_eta">Sort: Highest Rating, then ETA</option>
            </select>
          </div>
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {dishes.slice(0, visibleDishes).map((d) => {
              const canOrder = d.safe !== false && restaurant.is_open_now;
              return (
                <div
                  key={d.dish_id}
                  className={`group flex flex-col overflow-hidden rounded-3xl border bg-white shadow-card ${
                    canOrder ? "border-zinc-100" : "border-zinc-200 opacity-80"
                  }`}
                >
                  <FoodPhoto texts={[d.name, restaurant.cuisine]} alt={d.name} className="h-40 w-full" />
                  <div className="flex flex-1 flex-col p-4">
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="text-sm font-bold text-ink">{d.name}</h3>
                      <span className="shrink-0 text-sm font-extrabold text-ink">₹{d.price}</span>
                    </div>
                    <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-muted">
                      <span className="inline-flex items-center gap-0.5">
                        <Flame className="h-3 w-3 text-brand" /> Spice {d.spice_level}/5
                      </span>
                      <span>★ {d.rating}</span>
                      <span>
                        · {d.eta_minutes}m ({d.prep_minutes ?? 0}m prep + {d.travel_minutes ?? 0}m travel)
                      </span>
                      {d.allergens.length > 0 && <span>· {d.allergens.join(", ")}</span>}
                    </div>
                    {!canOrder && d.unsafe_reason && (
                      <p className="mt-2 rounded-lg bg-red-50 px-2.5 py-1 text-[11px] font-medium text-red-700">
                        {d.unsafe_reason}
                      </p>
                    )}
                    <button
                      onClick={() => handleAdd(d.dish_id)}
                      disabled={addingId === d.dish_id || !canOrder}
                      className="mt-auto inline-flex w-full items-center justify-center gap-1.5 rounded-xl bg-brand-soft px-4 py-2.5 text-xs font-bold text-brand transition hover:bg-brand hover:text-white disabled:bg-zinc-100 disabled:text-zinc-400"
                      style={{ marginTop: 14 }}
                    >
                      <Plus className="h-4 w-4" />
                      {addingId === d.dish_id ? "Adding…" : canOrder ? "Add to cart" : "Unavailable"}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          {dishes.length > DISH_PAGE_SIZE && (
            <div className="mt-8 flex items-center justify-center gap-3">
              {visibleDishes < dishes.length ? (
                <button
                  onClick={() => setVisibleDishes((n) => Math.min(n + DISH_PAGE_SIZE, dishes.length))}
                  className="rounded-full bg-ink px-6 py-3 text-sm font-bold text-white transition hover:bg-zinc-800"
                >
                  Show more dishes ({dishes.length - visibleDishes} left)
                </button>
              ) : (
                <button
                  onClick={() => setVisibleDishes(DISH_PAGE_SIZE)}
                  className="rounded-full border border-zinc-200 bg-white px-6 py-3 text-sm font-semibold text-zinc-700 transition hover:border-brand hover:text-brand"
                >
                  Show fewer dishes
                </button>
              )}
            </div>
          )}
        </>
      ) : null}
    </div>
  );
}
