"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Star, Clock, Sparkles, ShieldCheck, MapPin, ArrowRight, Search, LocateFixed, X, Flame, Plus } from "lucide-react";
import { apiFetch, DishItem, RestaurantSummary } from "@/lib/api";
import { CATEGORIES, HERO_WIKI_TITLE } from "@/lib/photos";
import { FoodPhoto } from "@/components/FoodPhoto";
import { useApp } from "@/components/AppProvider";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const PAGE_SIZE = 12;

export default function HomePage() {
  const { user, city, setCity, coords, locationStatus, requestLocation, dismissLocationPrompt, updateCartQty, setGenieOpen } = useApp();
  const [viewMode, setViewMode] = useState<"restaurants" | "dishes">("restaurants");
  const [restaurants, setRestaurants] = useState<RestaurantSummary[]>([]);
  const [dishes, setDishes] = useState<(DishItem & { city?: string; is_open_now?: boolean; distance_km?: number | null; safe?: boolean; unsafe_reason?: string | null })[]>([]);
  const [dishesTotal, setDishesTotal] = useState<number>(3000);
  const [catalogDishesTotal, setCatalogDishesTotal] = useState<number>(3000);
  const [cuisines, setCuisines] = useState<string[]>(CATEGORIES);
  const [selectedCuisine, setSelectedCuisine] = useState<string>("");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [openOnly, setOpenOnly] = useState<boolean>(false);
  const [cityOnly, setCityOnly] = useState<boolean>(false);
  const [vegOnly, setVegOnly] = useState<boolean>(false);
  const [maxPrice, setMaxPrice] = useState<string>("");
  const [minRating, setMinRating] = useState<string>("");
  const [maxEta, setMaxEta] = useState<string>("");
  const [dishSort, setDishSort] = useState<"eta_rating" | "rating_eta">("eta_rating");
  const [loading, setLoading] = useState(true);
  const [totalCount, setTotalCount] = useState<number>(120);
  const [visibleCount, setVisibleCount] = useState<number>(PAGE_SIZE);
  const [addingId, setAddingId] = useState<string | null>(null);
  const [dishErr, setDishErr] = useState<string>("");
  const [suggested, setSuggested] = useState<{ reason: string; dishes: any[] } | null>(null);

  useEffect(() => {
    apiFetch<{ reason: string; dishes: any[] }>(`/api/suggestions?city=${encodeURIComponent(city)}`)
      .then((d) => setSuggested(d?.dishes?.length ? d : null))
      .catch(() => setSuggested(null));
  }, [city, user?.email]);

  useEffect(() => {
    setVisibleCount(PAGE_SIZE);
    setLoading(true);
    const params = new URLSearchParams({
      city: cityOnly ? city : "all",
      user_city: city,
      open_only: openOnly ? "true" : "false",
    });
    if (coords) {
      params.set("lat", String(coords.lat));
      params.set("lng", String(coords.lng));
    }
    if (selectedCuisine) params.set("cuisine", selectedCuisine);
    if (searchQuery.trim()) params.set("query", searchQuery.trim());
    if (vegOnly) params.set("veg_only", "true");
    if (maxPrice) params.set("max_price", maxPrice);
    if (minRating) params.set("min_rating", minRating);
    if (maxEta) params.set("max_eta", maxEta);

    if (viewMode === "restaurants") {
      apiFetch<{ restaurants: RestaurantSummary[]; cuisines?: string[]; total?: number }>(
        `/api/restaurants?${params.toString()}`
      )
        .then((d) => {
          setRestaurants(d.restaurants || []);
          if (d.cuisines?.length) setCuisines(d.cuisines);
          if (typeof d.total === "number") setTotalCount(d.total);
        })
        .catch(() => setRestaurants([]))
        .finally(() => setLoading(false));
    } else {
      params.set("all", "true");
      params.set("limit", String(PAGE_SIZE));
      params.set("offset", "0");
      params.set("sort_by", dishSort);
      apiFetch<{ dishes: any[]; total: number; catalog_total: number }>(
        `/api/dishes?${params.toString()}`
      )
        .then((d) => {
          setDishes(d.dishes || []);
          setDishesTotal(d.total ?? 0);
          setCatalogDishesTotal(d.catalog_total ?? 3000);
        })
        .catch(() => setDishes([]))
        .finally(() => setLoading(false));
    }
  }, [viewMode, city, coords, selectedCuisine, searchQuery, openOnly, cityOnly, vegOnly, maxPrice, minRating, maxEta, dishSort]);

  const loadMoreDishes = async () => {
    const params = new URLSearchParams({
      all: "true",
      city: cityOnly ? city : "all",
      user_city: city,
      open_only: openOnly ? "true" : "false",
      offset: String(dishes.length),
      limit: String(PAGE_SIZE),
      sort_by: dishSort,
    });
    if (coords) {
      params.set("lat", String(coords.lat));
      params.set("lng", String(coords.lng));
    }
    if (selectedCuisine) params.set("cuisine", selectedCuisine);
    if (searchQuery.trim()) params.set("query", searchQuery.trim());
    if (vegOnly) params.set("veg_only", "true");
    if (maxPrice) params.set("max_price", maxPrice);
    if (minRating) params.set("min_rating", minRating);
    if (maxEta) params.set("max_eta", maxEta);
    if (vegOnly) params.set("veg_only", "true");
    if (maxPrice) params.set("max_price", maxPrice);
    if (minRating) params.set("min_rating", minRating);
    if (maxEta) params.set("max_eta", maxEta);
    const d = await apiFetch<{ dishes: any[] }>(`/api/dishes?${params.toString()}`);
    setDishes((prev) => [...prev, ...(d.dishes || [])]);
  };

  const handleAddDish = async (dishId: string) => {
    if (!user) {
      window.location.href = "/login";
      return;
    }
    setAddingId(dishId);
    setDishErr("");
    try {
      await updateCartQty(dishId, 1);
    } catch (e: any) {
      setDishErr(e.message);
    } finally {
      setAddingId(null);
    }
  };

  const scrollToRestaurants = () => {
    document.getElementById("restaurants")?.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <div className="mx-auto max-w-6xl px-4 sm:px-6">
      {/* Location Prompt Banner */}
      {locationStatus === "idle" && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-orange-100 bg-brand-soft px-4 py-3 text-sm">
          <div className="flex items-center gap-2.5 text-ink">
            <LocateFixed className="h-4 w-4 shrink-0 text-brand" />
            <span className="font-medium">
              Share your location to order restaurants nearest to you and show accurate ETAs.
            </span>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={requestLocation}
              className="rounded-full bg-brand px-4 py-1.5 text-xs font-bold text-white transition hover:bg-brand-dark"
            >
              Use my location
            </button>
            <button
              onClick={dismissLocationPrompt}
              aria-label="Dismiss location prompt"
              className="rounded-full p-1 text-zinc-500 hover:bg-white/70 hover:text-ink"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}

      {locationStatus === "denied" && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-zinc-200 bg-zinc-50 px-4 py-2.5 text-xs text-muted">
          <span>Location access was blocked. Showing restaurants sorted by {city}.</span>
          <button onClick={dismissLocationPrompt} className="font-semibold text-ink hover:underline">
            Dismiss
          </button>
        </div>
      )}

      {/* Hero */}
      <section className="grid items-center gap-8 py-10 md:grid-cols-2 md:py-16">
        <div className="space-y-6">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-brand-soft px-3.5 py-1.5 text-xs font-bold text-brand">
            <ShieldCheck className="h-3.5 w-3.5" /> Allergy & diet guardrails enforced in code
          </span>
          <h1 className="text-4xl font-extrabold leading-[1.1] tracking-tight text-ink sm:text-5xl">
            Good food, ordered safely in seconds.
          </h1>
          <p className="max-w-md text-base leading-relaxed text-muted">
            Explore all {totalCount} restaurants across 6 Indian cities, ordered by distance from your location.
            Browse menus or ask Genie for safe dishes that fit your diet and budget.
          </p>

          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <div className="flex items-center gap-2 rounded-2xl border border-zinc-200 bg-white px-3.5 py-3 shadow-sm">
              <MapPin className="h-4 w-4 shrink-0 text-brand" />
              <select
                value={city}
                onChange={(e) => setCity(e.target.value)}
                aria-label="Select city"
                className="bg-transparent text-sm font-semibold text-ink outline-none"
              >
                {CITIES.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>

            <button
              onClick={requestLocation}
              className="inline-flex items-center justify-center gap-2 rounded-2xl border border-zinc-200 bg-white px-4 py-3.5 text-sm font-semibold text-ink shadow-sm transition hover:border-brand hover:text-brand"
            >
              <LocateFixed className="h-4 w-4 text-brand" />
              {locationStatus === "requesting"
                ? "Locating…"
                : coords
                  ? "Update location"
                  : "Use my location"}
            </button>

            <button
              onClick={scrollToRestaurants}
              className="inline-flex items-center justify-center gap-2 rounded-2xl bg-brand px-6 py-3.5 text-sm font-bold text-white shadow-float transition hover:bg-brand-dark"
            >
              Order now <ArrowRight className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="group relative overflow-hidden rounded-[2rem] shadow-cardHover">
          <FoodPhoto
            texts={[HERO_WIKI_TITLE]}
            alt="Colorful Indian thali meal"
            className="aspect-[4/3] w-full"
            showCredit
          />
        </div>
      </section>

      {/* Categories / Cuisines */}
      <section className="py-6">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-xl font-bold text-ink">Browse by cuisine</h2>
          {selectedCuisine && (
            <button
              onClick={() => setSelectedCuisine("")}
              className="text-xs font-semibold text-brand hover:underline"
            >
              Show all cuisines
            </button>
          )}
        </div>
        <div className="no-scrollbar flex gap-4 overflow-x-auto pb-2">
          <button
            onClick={() => setSelectedCuisine("")}
            className="group flex shrink-0 flex-col items-center gap-2"
          >
            <div
              className={`rounded-full p-1 transition ${
                !selectedCuisine ? "ring-2 ring-brand ring-offset-2" : "ring-1 ring-zinc-100"
              }`}
            >
              <FoodPhoto
                texts={[HERO_WIKI_TITLE]}
                alt="All cuisines"
                className="h-20 w-20 rounded-full sm:h-24 sm:w-24"
              />
            </div>
            <span className={`text-xs font-semibold ${!selectedCuisine ? "text-brand" : "text-zinc-700"}`}>
              All
            </span>
          </button>
          {cuisines.map((cuisine) => {
            const active = selectedCuisine === cuisine;
            return (
              <button
                key={cuisine}
                onClick={() => setSelectedCuisine(active ? "" : cuisine)}
                className="group flex shrink-0 flex-col items-center gap-2"
              >
                <div
                  className={`rounded-full p-1 transition ${
                    active ? "ring-2 ring-brand ring-offset-2" : "ring-1 ring-zinc-100"
                  }`}
                >
                  <FoodPhoto
                    texts={[cuisine]}
                    alt={cuisine}
                    className="h-20 w-20 rounded-full sm:h-24 sm:w-24"
                  />
                </div>
                <span className={`text-xs font-semibold ${active ? "text-brand" : "text-zinc-700"}`}>
                  {cuisine}
                </span>
              </button>
            );
          })}
        </div>
      </section>

      {/* Suggested now (time + weather) */}
      {suggested && suggested.dishes.length > 0 && (
        <section className="pt-4 pb-2" aria-label="Suggested now">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-lg font-bold text-ink">Suggested now</h2>
              <p className="text-xs text-muted">{suggested.reason}</p>
            </div>
            <span className="inline-flex items-center gap-1 rounded-full bg-brand-soft px-3 py-1 text-[11px] font-semibold text-brand">
              <Sparkles className="h-3 w-3" /> Safe &amp; open now
            </span>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {suggested.dishes.map((d) => (
              <div
                key={d.dish_id}
                className="flex flex-col justify-between rounded-2xl border border-zinc-200/80 bg-white p-3.5 shadow-card transition hover:border-brand/40"
              >
                <div className="flex items-start gap-3">
                  <FoodPhoto
                    texts={[d.name, d.cuisine]}
                    alt={d.name}
                    className="h-16 w-16 shrink-0 rounded-xl"
                  />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-bold text-ink">{d.name}</p>
                    <p className="truncate text-xs text-muted">{d.restaurant}</p>
                    <p className="mt-0.5 text-[11px] font-medium text-emerald-700">{d.reason}</p>
                  </div>
                </div>
                <div className="mt-3 flex items-center justify-between border-t border-zinc-100 pt-2.5 text-xs">
                  <span className="font-bold text-ink">₹{d.price} · {d.eta_minutes} min</span>
                  <button
                    type="button"
                    disabled={addingId === d.dish_id}
                    onClick={() => handleAddDish(d.dish_id)}
                    className="inline-flex items-center gap-1 rounded-full bg-brand px-3 py-1 font-bold text-white transition hover:brightness-105 disabled:opacity-50"
                  >
                    <Plus className="h-3 w-3" /> Add
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Restaurants / All Dishes */}
      <section id="restaurants" className="py-8">
        <div className="mb-6 flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
          <div>
            <div className="mb-3 inline-flex rounded-full border border-zinc-200 bg-zinc-100 p-1">
              <button
                onClick={() => setViewMode("restaurants")}
                className={`rounded-full px-4 py-1.5 text-xs font-bold transition ${
                  viewMode === "restaurants" ? "bg-white text-ink shadow-sm" : "text-zinc-600 hover:text-ink"
                }`}
              >
                All restaurants ({totalCount})
              </button>
              <button
                onClick={() => setViewMode("dishes")}
                className={`rounded-full px-4 py-1.5 text-xs font-bold transition ${
                  viewMode === "dishes" ? "bg-white text-ink shadow-sm" : "text-zinc-600 hover:text-ink"
                }`}
              >
                All dishes ({catalogDishesTotal.toLocaleString()})
              </button>
            </div>
            <h2 className="text-2xl font-bold text-ink">
              {viewMode === "restaurants" ? "All restaurants" : "All dishes"}
              {selectedCuisine ? ` · ${selectedCuisine}` : ""}
            </h2>
            <p className="mt-1 text-sm text-muted">
              {loading
                ? "Loading…"
                : viewMode === "restaurants"
                  ? `Showing ${Math.min(visibleCount, restaurants.length)} of ${restaurants.length} restaurants · open first, nearest to ${city}`
                  : `Showing ${dishes.length} of ${dishesTotal.toLocaleString()} dishes · open first, nearest to ${city}`}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="flex items-center gap-2 rounded-full border border-zinc-200 bg-white px-3.5 py-2">
              <Search className="h-4 w-4 text-zinc-400" />
              <input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search name, cuisine, city…"
                aria-label="Search restaurants"
                className="w-44 bg-transparent text-xs font-medium text-ink outline-none placeholder:text-zinc-400"
              />
            </div>

            <button
              onClick={() => setOpenOnly((v) => !v)}
              className={`rounded-full border px-3.5 py-2 text-xs font-semibold transition ${
                openOnly
                  ? "border-brand bg-brand-soft text-brand"
                  : "border-zinc-200 bg-white text-zinc-700 hover:border-zinc-300"
              }`}
            >
              Open now
            </button>

            <button
              onClick={() => setCityOnly((v) => !v)}
              className={`rounded-full border px-3.5 py-2 text-xs font-semibold transition ${
                cityOnly
                  ? "border-brand bg-brand-soft text-brand"
                  : "border-zinc-200 bg-white text-zinc-700 hover:border-zinc-300"
              }`}
            >
              {city} only
            </button>

            <button
              onClick={() => setVegOnly((v) => !v)}
              className={`rounded-full border px-3.5 py-2 text-xs font-semibold transition ${
                vegOnly
                  ? "border-emerald-600 bg-emerald-50 text-emerald-700"
                  : "border-zinc-200 bg-white text-zinc-700 hover:border-zinc-300"
              }`}
            >
              Veg only
            </button>

            <select
              value={selectedCuisine}
              onChange={(e) => setSelectedCuisine(e.target.value)}
              aria-label="Filter by cuisine"
              className="rounded-full border border-zinc-200 bg-white px-3 py-2 text-xs font-semibold text-zinc-700 outline-none focus:border-brand"
            >
              <option value="">All cuisines</option>
              {cuisines.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>

            <select
              value={maxPrice}
              onChange={(e) => setMaxPrice(e.target.value)}
              aria-label="Max price"
              className="rounded-full border border-zinc-200 bg-white px-3 py-2 text-xs font-semibold text-zinc-700 outline-none focus:border-brand"
            >
              <option value="">Any price</option>
              <option value="150">Under ₹150</option>
              <option value="250">Under ₹250</option>
              <option value="350">Under ₹350</option>
              <option value="500">Under ₹500</option>
            </select>

            <select
              value={minRating}
              onChange={(e) => setMinRating(e.target.value)}
              aria-label="Min rating"
              className="rounded-full border border-zinc-200 bg-white px-3 py-2 text-xs font-semibold text-zinc-700 outline-none focus:border-brand"
            >
              <option value="">Any rating</option>
              <option value="4.0">4.0+ ★</option>
              <option value="4.3">4.3+ ★</option>
              <option value="4.5">4.5+ ★</option>
            </select>

            <select
              value={maxEta}
              onChange={(e) => setMaxEta(e.target.value)}
              aria-label="Max delivery ETA"
              className="rounded-full border border-zinc-200 bg-white px-3 py-2 text-xs font-semibold text-zinc-700 outline-none focus:border-brand"
            >
              <option value="">Any ETA</option>
              <option value="25">≤ 25 min</option>
              <option value="35">≤ 35 min</option>
              <option value="45">≤ 45 min</option>
            </select>

            {viewMode === "dishes" && (
              <select
                value={dishSort}
                onChange={(e) => setDishSort(e.target.value as "eta_rating" | "rating_eta")}
                aria-label="Sort dishes"
                className="rounded-full border border-zinc-200 bg-white px-3.5 py-2 text-xs font-semibold text-zinc-700 outline-none focus:border-brand"
              >
                <option value="eta_rating">Sort: Fastest ETA, then Rating</option>
                <option value="rating_eta">Sort: Highest Rating, then ETA</option>
              </select>
            )}
          </div>
        </div>

        {dishErr && (
          <div className="mb-4 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {dishErr}
          </div>
        )}

        {loading ? (
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3, 4, 5, 6].map((i) => (
              <div key={i} className="h-64 animate-pulse rounded-3xl bg-zinc-100" />
            ))}
          </div>
        ) : viewMode === "dishes" ? (
          dishes.length === 0 ? (
            <div className="rounded-3xl border border-zinc-100 bg-zinc-50 p-10 text-center">
              <p className="text-sm font-medium text-muted">No dishes match your current filters.</p>
              <button
                onClick={() => {
                  setSelectedCuisine("");
                  setSearchQuery("");
                  setOpenOnly(false);
                  setCityOnly(false);
                }}
                className="mt-4 rounded-full bg-brand px-5 py-2 text-xs font-bold text-white"
              >
                Reset all filters
              </button>
            </div>
          ) : (
            <>
              <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
                {dishes.map((d) => {
                  const canOrder = d.safe !== false && d.is_open_now !== false;
                  return (
                    <div
                      key={d.dish_id}
                      className={`group flex flex-col overflow-hidden rounded-3xl border bg-white shadow-card ${
                        canOrder ? "border-zinc-100" : "border-zinc-200 opacity-80"
                      }`}
                    >
                      <div className="relative">
                        <FoodPhoto texts={[d.name, d.cuisine]} alt={d.name} className="h-40 w-full" />
                        <span
                          className={`absolute left-3 top-3 rounded-full px-2.5 py-0.5 text-[11px] font-bold shadow-sm ${
                            d.is_open_now ? "bg-emerald-600 text-white" : "bg-zinc-800/85 text-white"
                          }`}
                        >
                          {d.is_open_now ? "Open" : "Closed"}
                        </span>
                      </div>
                      <div className="flex flex-1 flex-col p-4">
                        <div className="flex items-start justify-between gap-2">
                          <h3 className="text-sm font-bold text-ink">{d.name}</h3>
                          <span className="shrink-0 text-sm font-extrabold text-ink">₹{d.price}</span>
                        </div>
                        <Link
                          href={`/restaurant/${d.restaurant_id}`}
                          className="mt-1 text-xs font-medium text-brand hover:underline"
                        >
                          {d.restaurant} · {d.city}
                        </Link>
                        <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-muted">
                          <span className="inline-flex items-center gap-0.5">
                            <Flame className="h-3 w-3 text-brand" /> Spice {d.spice_level}/5
                          </span>
                          <span>★ {d.rating}</span>
                          <span>· {d.eta_minutes}m ({d.prep_minutes ?? 0}p + {d.travel_minutes ?? 0}t)</span>
                        </div>
                        {!canOrder && d.unsafe_reason && (
                          <p className="mt-2 rounded-lg bg-red-50 px-2.5 py-1 text-[11px] font-medium text-red-700">
                            {d.unsafe_reason}
                          </p>
                        )}
                        <button
                          onClick={() => handleAddDish(d.dish_id)}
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
              {dishes.length < dishesTotal && (
                <div className="mt-8 flex justify-center">
                  <button
                    onClick={loadMoreDishes}
                    className="rounded-full bg-ink px-6 py-3 text-sm font-bold text-white transition hover:bg-zinc-800"
                  >
                    Show more dishes ({dishesTotal - dishes.length} left)
                  </button>
                </div>
              )}
            </>
          )
        ) : restaurants.length === 0 ? (
          <div className="rounded-3xl border border-zinc-100 bg-zinc-50 p-10 text-center">
            <p className="text-sm font-medium text-muted">No restaurants match your current filters.</p>
            <button
              onClick={() => {
                setSelectedCuisine("");
                setSearchQuery("");
                setOpenOnly(false);
                setCityOnly(false);
              }}
              className="mt-4 rounded-full bg-brand px-5 py-2 text-xs font-bold text-white"
            >
              Reset all filters
            </button>
          </div>
        ) : (
          <>
            <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
              {restaurants.slice(0, visibleCount).map((r) => (
                <Link
                  key={r.restaurant_id}
                  href={`/restaurant/${r.restaurant_id}`}
                  className="group overflow-hidden rounded-3xl border border-zinc-100 bg-white shadow-card transition hover:-translate-y-1 hover:shadow-cardHover"
                >
                  <div className="relative">
                    <FoodPhoto
                      texts={[r.cuisine, r.name]}
                      alt={`${r.name} - ${r.cuisine}`}
                      className="h-44 w-full"
                    />
                    <span
                      className={`absolute left-3 top-3 rounded-full px-2.5 py-0.5 text-[11px] font-bold shadow-sm ${
                        r.is_open_now
                          ? "bg-emerald-600 text-white"
                          : "bg-zinc-800/85 text-white"
                      }`}
                    >
                      {r.is_open_now ? "Open" : "Closed"}
                    </span>
                  </div>
                  <div className="p-4">
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="text-base font-bold text-ink">{r.name}</h3>
                      <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-bold text-emerald-700">
                        <Star className="h-3 w-3 fill-emerald-600 text-emerald-600" />
                        {r.rating}
                      </span>
                    </div>
                    <p className="mt-1 text-xs font-medium text-muted">
                      {r.cuisine} · {r.city} · {r.price_band === 1 ? "Budget" : r.price_band === 3 ? "Premium" : "Moderate"}
                    </p>
                    <div className="mt-3 flex items-center justify-between border-t border-zinc-100 pt-3 text-xs text-zinc-600">
                      <span className="inline-flex items-center gap-1 font-semibold">
                        <Clock className="h-3.5 w-3.5 text-brand" />{" "}
                        {r.city === city
                          ? `~${r.eta_minutes} min (${r.prep_minutes ?? 15}p + ${r.travel_minutes ?? 0}t)`
                          : `~${r.eta_minutes} min · ${r.distance_km != null ? `${r.distance_km} km` : ""}`}
                      </span>
                      <span>{r.open_hours}</span>
                    </div>
                  </div>
                </Link>
              ))}
            </div>

            {restaurants.length > PAGE_SIZE && (
              <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
                {visibleCount < restaurants.length ? (
                  <>
                    <button
                      onClick={() => setVisibleCount((n) => Math.min(n + PAGE_SIZE, restaurants.length))}
                      className="rounded-full bg-ink px-6 py-3 text-sm font-bold text-white transition hover:bg-zinc-800"
                    >
                      Show more ({restaurants.length - visibleCount} left)
                    </button>
                    <button
                      onClick={() => setVisibleCount(restaurants.length)}
                      className="rounded-full border border-zinc-200 bg-white px-5 py-3 text-sm font-semibold text-zinc-700 transition hover:border-brand hover:text-brand"
                    >
                      Show all ({restaurants.length})
                    </button>
                  </>
                ) : (
                  <button
                    onClick={() => {
                      setVisibleCount(PAGE_SIZE);
                      document.getElementById("restaurants")?.scrollIntoView({ behavior: "smooth" });
                    }}
                    className="rounded-full border border-zinc-200 bg-white px-6 py-3 text-sm font-semibold text-zinc-700 transition hover:border-brand hover:text-brand"
                  >
                    Show less
                  </button>
                )}
              </div>
            )}
          </>
        )}
      </section>

      {/* Meet Genie */}
      <section className="my-10 overflow-hidden rounded-[2rem] bg-brand-soft p-8 sm:p-12">
        <div className="flex flex-col items-start justify-between gap-6 md:flex-row md:items-center">
          <div className="max-w-xl space-y-3">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-white px-3 py-1 text-xs font-bold text-brand shadow-sm">
              <Sparkles className="h-3.5 w-3.5" /> Meet Genie
            </span>
            <h2 className="text-2xl font-extrabold text-ink sm:text-3xl">
              Your AI food assistant that never forgets your allergies.
            </h2>
            <p className="text-sm leading-relaxed text-zinc-700">
              Ask Genie in English, Hinglish, or by voice. It calls Twiggy&apos;s MCP tools directly,
              shows every step, blocks unsafe dishes in code, and waits for your explicit yes before ordering.
            </p>
          </div>
          <button
            onClick={() => setGenieOpen(true)}
            className="inline-flex shrink-0 items-center gap-2 rounded-full bg-ink px-6 py-3.5 text-sm font-bold text-white transition hover:bg-zinc-800"
          >
            <Sparkles className="h-4 w-4 text-brand" /> Try Ask Genie
          </button>
        </div>
      </section>
    </div>
  );
}
