"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Sparkles, X, Send, Mic, MicOff, CheckCircle2, ChevronDown, ShieldCheck } from "lucide-react";
import { useApp } from "./AppProvider";
import { getCsrfCookie } from "@/lib/api";

export function GenieWidget() {
  const {
    user,
    cart,
    mcpConnected,
    setMcpConnected,
    genieOpen,
    setGenieOpen,
    messages,
    setMessages,
    refreshCart,
    setActiveOrderId,
  } = useApp();
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [listening, setListening] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const router = useRouter();

  useEffect(() => {
    if (genieOpen) endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, genieOpen]);

  const sendMessage = async (textOverride?: string) => {
    const text = (textOverride ?? input).trim();
    if (!text || sending) return;
    if (!user) {
      setGenieOpen(false);
      router.push("/login");
      return;
    }
    setInput("");
    setSending(true);

    const history = [
      ...messages.map((m) => ({ role: m.role, content: m.text })),
      { role: "user", content: text },
    ];
    setMessages((prev) => [
      ...prev,
      { role: "user", text, tools: [] },
      { role: "assistant", text: "", tools: [] },
    ]);

    try {
      const headers: Record<string, string> = { "Content-Type": "application/json" };
      const csrf = getCsrfCookie();
      if (csrf) headers["X-CSRF-Token"] = csrf;

      const res = await fetch("/api/chat", {
        method: "POST",
        headers,
        credentials: "include",
        body: JSON.stringify({ messages: history }),
      });
      if (!res.ok || !res.body) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.error || `Request failed (${res.status})`);
      }

      const reader = res.body.getReader();
      const dec = new TextDecoder();
      let buf = "";
      let fullText = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        const parts = buf.split("\n\n");
        buf = parts.pop() || "";
        for (const chunk of parts) {
          if (!chunk.startsWith("data: ")) continue;
          const ev = JSON.parse(chunk.slice(6));
          if (ev.type === "mcp_status") {
            setMcpConnected(Boolean(ev.connected));
          } else if (ev.type === "token") {
            fullText += ev.text;
            setMessages((prev) => {
              const copy = [...prev];
              copy[copy.length - 1] = { ...copy[copy.length - 1], text: fullText };
              return copy;
            });
          } else if (ev.type === "tool_call") {
            setMessages((prev) => {
              const copy = [...prev];
              const last = { ...copy[copy.length - 1] };
              last.tools = [...(last.tools || []), { id: ev.id, name: ev.name, args: ev.args }];
              copy[copy.length - 1] = last;
              return copy;
            });
          } else if (ev.type === "tool_result") {
            setMessages((prev) => {
              const copy = [...prev];
              const last = { ...copy[copy.length - 1] };
              last.tools = (last.tools || []).map((t) =>
                t.id === ev.id ? { ...t, result: ev.result, error: ev.error } : t
              );
              copy[copy.length - 1] = last;
              return copy;
            });
          } else if (ev.type === "cart") {
            await refreshCart();
          } else if (ev.type === "order" && ev.order?.order_id) {
            setActiveOrderId(ev.order.order_id);
            await refreshCart();
          } else if (ev.type === "done" && typeof ev.mcp_connected === "boolean") {
            setMcpConnected(ev.mcp_connected);
          }
        }
      }
    } catch (e: any) {
      setMessages((prev) => {
        const copy = [...prev];
        copy[copy.length - 1] = {
          role: "assistant",
          text: e?.message || "Something went wrong. Please try again.",
          tools: [],
        };
        return copy;
      });
    } finally {
      setSending(false);
    }
  };

  const toggleVoice = () => {
    const w = window as any;
    const SR = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!SR) {
      alert("Speech recognition is not supported in this browser.");
      return;
    }
    const rec = new SR();
    rec.lang = "en-IN";
    setListening(true);
    rec.onresult = (e: any) => {
      setInput(e.results?.[0]?.[0]?.transcript || "");
      setListening(false);
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    rec.start();
  };

  return (
    <>
      {!genieOpen && (
        <button
          onClick={() => setGenieOpen(true)}
          aria-label="Ask Genie"
          className="fixed bottom-5 right-5 z-50 inline-flex items-center gap-2 rounded-full bg-brand px-5 py-3.5 text-sm font-bold text-white shadow-float transition hover:scale-[1.03] hover:bg-brand-dark"
        >
          <Sparkles className="h-4 w-4" />
          <span>Ask Genie</span>
        </button>
      )}

      {genieOpen && (
        <div
          role="dialog"
          aria-label="Genie chat assistant"
          className="fixed inset-0 z-50 flex flex-col bg-white sm:inset-auto sm:bottom-5 sm:right-5 sm:h-[620px] sm:w-[410px] sm:rounded-3xl sm:border sm:border-zinc-200 sm:shadow-2xl"
        >
          {/* Header */}
          <div className="flex items-center justify-between border-b border-zinc-100 px-4 py-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-soft text-brand">
                <Sparkles className="h-4 w-4" />
              </div>
              <div>
                <p className="text-sm font-bold text-ink">Genie</p>
                {mcpConnected ? (
                  <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700">
                    <ShieldCheck className="h-3 w-3" /> Connected via MCP
                  </span>
                ) : (
                  <span className="text-[11px] text-muted">Guardrailed AI ordering</span>
                )}
              </div>
            </div>
            <button
              onClick={() => setGenieOpen(false)}
              aria-label="Close Genie chat"
              className="rounded-full p-2 text-zinc-500 transition hover:bg-zinc-100 hover:text-ink"
            >
              <X className="h-5 w-5" />
            </button>
          </div>

          {/* Messages */}
          <div className="flex-1 space-y-3 overflow-y-auto px-4 py-4">
            {messages.map((m, i) => (
              <div key={i} className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}>
                {m.tools && m.tools.length > 0 && (
                  <div className="mb-1.5 w-full max-w-[92%] space-y-1">
                    {m.tools.map((t, ti) => (
                      <details
                        key={t.id || ti}
                        className="rounded-xl border border-zinc-200 bg-zinc-50 px-2.5 py-1.5 text-[11px]"
                      >
                        <summary className="flex cursor-pointer items-center justify-between font-mono font-semibold text-zinc-700">
                          <span className="truncate">{t.name}</span>
                          <ChevronDown className="h-3 w-3 shrink-0 text-zinc-400" />
                        </summary>
                        <pre className="mt-1.5 max-h-32 overflow-auto whitespace-pre-wrap break-words text-[10px] text-zinc-600">
                          {JSON.stringify({ args: t.args, result: t.result ?? "running..." }, null, 2)}
                        </pre>
                      </details>
                    ))}
                  </div>
                )}
                <div
                  className={`max-w-[88%] whitespace-pre-wrap rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed ${
                    m.role === "user"
                      ? "rounded-br-sm bg-brand text-white"
                      : "rounded-bl-sm bg-zinc-100 text-ink"
                  }`}
                >
                  {m.text || (sending && i === messages.length - 1 ? "Thinking…" : "")}
                </div>
              </div>
            ))}
            <div ref={endRef} />
          </div>

          {/* Live Cart Preview Bar */}
          {cart.items.length > 0 && (
            <div className="mx-3 mb-2 flex items-center justify-between rounded-2xl border border-orange-100 bg-brand-soft px-3 py-2 text-xs">
              <div>
                <p className="font-semibold text-ink">
                  {cart.items.length} item(s) · ₹{cart.total}
                </p>
                <p className="text-[11px] text-zinc-600">
                  {cart.eta_minutes ? `ETA ~${cart.eta_minutes} min` : "Ready to preview"}
                </p>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  onClick={() => sendMessage("yes")}
                  className="inline-flex items-center gap-1 rounded-full bg-brand px-3 py-1.5 text-[11px] font-bold text-white hover:bg-brand-dark"
                >
                  <CheckCircle2 className="h-3 w-3" /> Confirm
                </button>
                <Link
                  href="/cart"
                  onClick={() => setGenieOpen(false)}
                  className="rounded-full bg-white px-2.5 py-1.5 text-[11px] font-semibold text-ink"
                >
                  View
                </Link>
              </div>
            </div>
          )}

          {/* Quick prompts */}
          <div className="no-scrollbar flex gap-1.5 overflow-x-auto border-t border-zinc-100 px-3 py-2">
            {[
              "Spicy veg under ₹300",
              "Light dinner under ₹350",
              "Kuch healthy suggest karo",
            ].map((p) => (
              <button
                key={p}
                onClick={() => sendMessage(p)}
                className="shrink-0 rounded-full border border-zinc-200 bg-white px-2.5 py-1 text-[11px] font-medium text-zinc-700 hover:border-brand hover:text-brand"
              >
                {p}
              </button>
            ))}
          </div>

          {/* Composer */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage();
            }}
            className="flex items-center gap-2 border-t border-zinc-100 p-3"
          >
            <button
              type="button"
              onClick={toggleVoice}
              aria-label="Voice input"
              className={`rounded-full p-2.5 transition ${
                listening ? "bg-red-100 text-red-600" : "bg-zinc-100 text-zinc-600 hover:bg-zinc-200"
              }`}
            >
              {listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
            </button>
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={user ? "Ask for spicy veg under ₹300…" : "Sign in to chat with Genie"}
              className="flex-1 rounded-full border border-zinc-200 bg-zinc-50 px-4 py-2 text-sm text-ink outline-none focus:border-brand focus:bg-white"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              aria-label="Send message"
              className="rounded-full bg-brand p-2.5 text-white transition hover:bg-brand-dark disabled:opacity-40"
            >
              <Send className="h-4 w-4" />
            </button>
          </form>
        </div>
      )}
    </>
  );
}
