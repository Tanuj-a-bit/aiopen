"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Star, Clock, Sparkles, ShieldCheck, MapPin, ArrowRight } from "lucide-react";
import { apiFetch, RestaurantSummary } from "@/lib/api";
import { CATEGORIES, HERO_WIKI_TITLE } from "@/lib/photos";
import { FoodPhoto } from "@/components/FoodPhoto";
import { useApp } from "@/components/AppProvider";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];

export default function HomePage() {
  const { city, setCity, setGenieOpen } = useApp();
  const [restaurants, setRestaurants] = useState<RestaurantSummary[]>([]);
  const [selectedCategory, setSelectedCategory] = useState<string>("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams({ city, open_only: "true" });
    if (selectedCategory) params.set("cuisine", selectedCategory);
    apiFetch<{ restaurants: RestaurantSummary[] }>(`/api/restaurants?${params.toString()}`)
      .then((d) => setRestaurants(d.restaurants || []))
      .catch(() => setRestaurants([]))
      .finally(() => setLoading(false));
  }, [city, selectedCategory]);

  const scrollToRestaurants = () => {
    document.getElementById("restaurants")?.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <div className="mx-auto max-w-6xl px-4 sm:px-6">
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
            Explore 120 restaurants across 6 Indian cities. Browse menus or ask Genie to find
            dishes that respect your diet, allergens, and budget.
          </p>

          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <div className="flex items-center gap-2 rounded-2xl border border-zinc-200 bg-white px-3.5 py-3 shadow-sm">
              <MapPin className="h-4 w-4 shrink-0 text-brand" />
              <select
                value={city}
                onChange={(e) => {
                  setCity(e.target.value);
                  setSelectedCategory("");
                }}
                aria-label="Select city"
                className="bg-transparent text-sm font-semibold text-ink outline-none"
              >
                {CITIES.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>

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

      {/* Categories */}
      <section className="py-6">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-xl font-bold text-ink">Browse by craving</h2>
          {selectedCategory && (
            <button
              onClick={() => setSelectedCategory("")}
              className="text-xs font-semibold text-brand hover:underline"
            >
              Clear filter
            </button>
          )}
        </div>
        <div className="no-scrollbar flex gap-4 overflow-x-auto pb-2">
          {CATEGORIES.map((cat) => {
            const active = selectedCategory === cat;
            return (
              <button
                key={cat}
                onClick={() => setSelectedCategory(active ? "" : cat)}
                className="group flex shrink-0 flex-col items-center gap-2"
              >
                <div
                  className={`rounded-full p-1 transition ${
                    active ? "ring-2 ring-brand ring-offset-2" : "ring-1 ring-zinc-100"
                  }`}
                >
                  <FoodPhoto
                    texts={[cat]}
                    alt={cat}
                    className="h-20 w-20 rounded-full sm:h-24 sm:w-24"
                  />
                </div>
                <span className={`text-xs font-semibold ${active ? "text-brand" : "text-zinc-700"}`}>
                  {cat}
                </span>
              </button>
            );
          })}
        </div>
      </section>

      {/* Restaurants */}
      <section id="restaurants" className="py-8">
        <div className="mb-6 flex items-end justify-between">
          <div>
            <h2 className="text-2xl font-bold text-ink">
              Open in {city}
              {selectedCategory ? ` · ${selectedCategory}` : ""}
            </h2>
            <p className="mt-1 text-sm text-muted">
              {loading ? "Loading restaurants…" : `${restaurants.length} restaurants open right now`}
            </p>
          </div>
        </div>

        {loading ? (
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3, 4, 5, 6].map((i) => (
              <div key={i} className="h-64 animate-pulse rounded-3xl bg-zinc-100" />
            ))}
          </div>
        ) : restaurants.length === 0 ? (
          <div className="rounded-3xl border border-zinc-100 bg-zinc-50 p-10 text-center">
            <p className="text-sm font-medium text-muted">No open restaurants match this filter right now.</p>
          </div>
        ) : (
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {restaurants.map((r) => (
              <Link
                key={r.restaurant_id}
                href={`/restaurant/${r.restaurant_id}`}
                className="group overflow-hidden rounded-3xl border border-zinc-100 bg-white shadow-card transition hover:-translate-y-1 hover:shadow-cardHover"
              >
                <FoodPhoto
                  texts={[r.name, r.cuisine]}
                  alt={`${r.name} - ${r.cuisine}`}
                  className="h-44 w-full"
                />
                <div className="p-4">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="text-base font-bold text-ink">{r.name}</h3>
                    <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-bold text-emerald-700">
                      <Star className="h-3 w-3 fill-emerald-600 text-emerald-600" />
                      {r.rating}
                    </span>
                  </div>
                  <p className="mt-1 text-xs font-medium text-muted">
                    {r.cuisine} · {"₹".repeat(Math.max(1, Math.min(4, r.price_band || 2)))}
                  </p>
                  <div className="mt-3 flex items-center justify-between border-t border-zinc-100 pt-3 text-xs text-zinc-600">
                    <span className="inline-flex items-center gap-1 font-semibold">
                      <Clock className="h-3.5 w-3.5 text-brand" /> {r.eta_minutes} min
                    </span>
                    <span>{r.open_hours}</span>
                  </div>
                </div>
              </Link>
            ))}
          </div>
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
