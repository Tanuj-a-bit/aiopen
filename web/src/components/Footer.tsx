import React from "react";
import Link from "next/link";

export function Footer() {
  return (
    <footer className="mt-16 border-t border-zinc-100 bg-zinc-50/70">
      <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-10 text-sm text-muted sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <div>
          <p className="font-bold text-ink">twiggy</p>
          <p className="mt-1 text-xs">
            Safe, guardrail-enforced AI food ordering powered by FastAPI, Next.js, LangGraph, Supabase, and MCP.
          </p>
        </div>
        <div className="flex flex-wrap gap-5 text-xs font-medium">
          <Link href="/" className="hover:text-ink">Home</Link>
          <Link href="/cart" className="hover:text-ink">Cart</Link>
          <Link href="/orders" className="hover:text-ink">Orders</Link>
          <Link href="/profile" className="hover:text-ink">Profile</Link>
          <a href="/api/health" className="hover:text-ink">API Health</a>
        </div>
        <p className="text-[11px] text-zinc-500">
          Food photos are freely licensed via{" "}
          <a
            href="https://commons.wikimedia.org"
            target="_blank"
            rel="noopener noreferrer"
            className="underline hover:text-ink"
          >
            Wikipedia / Wikimedia Commons
          </a>
          .
        </p>
      </div>
    </footer>
  );
}
