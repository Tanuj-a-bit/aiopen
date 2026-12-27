"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Sparkles,
  X,
  Send,
  Mic,
  MicOff,
  CheckCircle2,
  XCircle,
  ShieldCheck,
  RotateCcw,
  Check,
  Loader2,
  ShoppingBag,
  Clock,
  Volume2,
  VolumeX,
} from "lucide-react";
import { useApp, ToolTrace } from "./AppProvider";
import { getCsrfCookie } from "@/lib/api";

const TOOL_LABELS: Record<string, string> = {
  search_restaurants: "Searched dishes",
  get_menu: "Checked menu",
  add_to_cart: "Updated cart",
  view_cart: "Viewed cart",
  preview_order: "Prepared preview",
  place_order: "Placed order",
  track_order: "Tracked order",
  cancel_order: "Cancelled order",
};

function summarizeTool(t: ToolTrace): string {
  if (t.error) return t.error;
  if (t.result === undefined) return "Running…";
  if (t.name === "search_restaurants" || t.name === "get_menu") {
    const n = t.result?.dishes?.length ?? 0;
    return `Searched dishes: ${n} found`;
  }
  if (t.name === "add_to_cart") {
    const n = t.result?.items?.length ?? 0;
    return `Updated cart: ${n} item${n === 1 ? "" : "s"} (₹${t.result?.total ?? 0})`;
  }
  if (t.name === "view_cart") {
    const n = t.result?.items?.length ?? 0;
    return `Cart: ${n} item${n === 1 ? "" : "s"} (₹${t.result?.total ?? 0})`;
  }
  if (t.name === "preview_order") {
    return `Preview ready: ₹${t.result?.total ?? 0}`;
  }
  if (t.name === "place_order") {
    return t.result?.order_id ? `Order ${t.result.order_id}: ${t.result.status}` : (t.result?.message || t.result?.status || "Confirmation needed");
  }
  if (t.name === "track_order" || t.name === "cancel_order") {
    return `Order ${t.result?.order_id || ""}: ${t.result?.status || "done"}`.trim();
  }
  return TOOL_LABELS[t.name] || t.name;
}

/** Render **bold** and `code` safely as React nodes without dangerouslySetInnerHTML. */
function FormattedText({ text }: { text: string }) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return (
    <>
      {parts.map((part, idx) => {
        if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
          return (
            <strong key={idx} className="font-bold">
              {part.slice(2, -2)}
            </strong>
          );
        }
        if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
          return (
            <code
              key={idx}
              className="rounded bg-black/5 px-1 py-0.5 font-mono text-[12px]"
            >
              {part.slice(1, -1)}
            </code>
          );
        }
        return <React.Fragment key={idx}>{part}</React.Fragment>;
      })}
    </>
  );
}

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
    clearCart,
    activeOrderId,
    setActiveOrderId,
  } = useApp();
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [chatId, setChatId] = useState(() =>
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID()
      : Math.random().toString(36).slice(2)
  );
  const [listening, setListening] = useState(false);
  const [voiceOut, setVoiceOut] = useState(true);
  const [rejecting, setRejecting] = useState(false);
  const [expandedTool, setExpandedTool] = useState<string | null>(null);
  const [liveOrder, setLiveOrder] = useState<{ order_id: string; status: string; total: number } | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const router = useRouter();

  useEffect(() => {
    if (genieOpen) endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, genieOpen, liveOrder]);

  useEffect(() => {
    if (!user) setLiveOrder(null);
  }, [user]);

  useEffect(() => {
    if (!activeOrderId) {
      return;
    }
    setLiveOrder((prev) => (prev && prev.order_id !== activeOrderId ? null : prev));
    const es = new EventSource(`/api/orders/${encodeURIComponent(activeOrderId)}/stream`, {
      withCredentials: true,
    });
    es.onmessage = (e) => {
      try {
        const data = JSON.parse(e.data);
        if (data.error) {
          es.close();
          return;
        }
        setLiveOrder(data);
        if (data.status === "DELIVERED" || data.status === "CANCELLED") {
          es.close();
          try {
            localStorage.removeItem("twiggy_active_order_id");
          } catch {
            // ignore storage errors
          }
          setActiveOrderId(null);
        }
      } catch {
        // ignore malformed SSE chunk
      }
    };
    es.onerror = () => {
      // Let EventSource automatically reconnect on temporary errors
    };
    return () => es.close();
  }, [activeOrderId, setActiveOrderId]);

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
        body: JSON.stringify({ messages: history, chat_id: chatId }),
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
          } else if (ev.type === "error") {
            setMcpConnected(false);
            fullText = ev.error || "Could not connect to MCP server. Please try again.";
            setMessages((prev) => {
              const copy = [...prev];
              copy[copy.length - 1] = { ...copy[copy.length - 1], text: fullText };
              return copy;
            });
          } else if (ev.type === "token") {
            fullText += ev.text;
            setMessages((prev) => {
              const copy = [...prev];
              copy[copy.length - 1] = { ...copy[copy.length - 1], text: fullText };
              return copy;
            });
          } else if (ev.type === "choices") {
            setMessages((prev) => [...prev.slice(0, -1), { ...prev[prev.length - 1], choices: ev.options }]);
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

  const speakText = (text: string) => {
    if (!voiceOut || typeof window === "undefined" || !("speechSynthesis" in window)) return;
    const clean = text.replace(/[*`#]/g, "").replace(/₹\s*(\d+)/g, "$1 rupees").trim();
    if (!clean) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(clean);
    utter.lang = "en-IN";
    window.speechSynthesis.speak(utter);
  };

  useEffect(() => {
    if (!sending && messages.length > 1) {
      const last = messages[messages.length - 1];
      if (last.role === "assistant" && last.text) {
        let toSpeak = last.text;
        const previewed = last.tools?.some((t) => t.name === "preview_order");
        if (previewed && cart?.total && !/(?:₹|rs\.?|rupees)\s*\d+|\d+\s*rupees/i.test(toSpeak)) {
          toSpeak = `Total ${cart.total} rupees. ${toSpeak}`;
        }
        speakText(toSpeak);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sending]);

  const handleReject = async () => {
    if (rejecting || sending) return;
    setRejecting(true);
    try {
      await clearCart();
      setMessages((prev) => [
        ...prev,
        { role: "user", text: "Reject order", tools: [] },
        {
          role: "assistant",
          text: "No problem — I've cancelled that preview and cleared your cart. Tell me what you'd like instead!",
          tools: [],
        },
      ]);
    } catch (e: any) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", text: e?.message || "Could not clear cart.", tools: [] },
      ]);
    } finally {
      setRejecting(false);
    }
  };

  const buildGreetingMessages = () => {
    const base: {
      role: "assistant" | "user";
      text: string;
      tools?: ToolTrace[];
      choices?: { label: string; send: string; swap?: boolean; dish?: any }[];
    }[] = [
      {
        role: "assistant",
        text: "Hi! I'm Genie. Tell me what you're craving, your budget, or any allergies — I'll find safe dishes and prepare a cart preview for your confirmation.",
        tools: [],
      },
    ];
    const u = user?.preferences?.usual_order?.[0];
    if (u) {
      base.push({
        role: "assistant",
        text: `Your usual from ${u.restaurant}: ${u.name}, ₹${u.price}?`,
        tools: [],
        choices: [{ label: `Add ${u.name} · ₹${u.price}`, send: `Add ${u.name} from ${u.restaurant}` }],
      });
    }
    return base;
  };

  useEffect(() => {
    const u = user?.preferences?.usual_order?.[0];
    if (u && messages.length === 1 && !messages.some((m) => m.text.includes("Your usual from"))) {
      setMessages(buildGreetingMessages());
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.preferences?.usual_order]);

  const handleResetChat = () => {
    if (sending) return;
    setExpandedTool(null);
    setChatId(
      typeof crypto !== "undefined" && "randomUUID" in crypto
        ? crypto.randomUUID()
        : Math.random().toString(36).slice(2)
    );
    setMessages(buildGreetingMessages());
  };

  const toggleVoice = () => {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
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
      const transcript = (e.results?.[0]?.[0]?.transcript || "").trim();
      setListening(false);
      if (transcript) {
        void sendMessage(transcript);
      }
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    window.speechSynthesis?.cancel();
    rec.start();
  };

  return (
    <>
      {!genieOpen && (
        <button
          onClick={() => setGenieOpen(true)}
          aria-label="Ask Genie"
          className="fixed bottom-5 right-5 z-50 inline-flex items-center gap-2 rounded-full bg-gradient-to-r from-brand to-orange-500 px-5 py-3.5 text-sm font-bold text-white shadow-float transition hover:scale-[1.03] hover:brightness-105"
        >
          <Sparkles className="h-4 w-4" />
          <span>Ask Genie</span>
        </button>
      )}

      {genieOpen && (
        <div
          role="dialog"
          aria-label="Genie chat assistant"
          className="fixed inset-0 z-50 flex flex-col overflow-hidden bg-zinc-50 sm:inset-auto sm:bottom-5 sm:right-5 sm:h-[650px] sm:w-[420px] sm:rounded-3xl sm:border sm:border-zinc-200/80 sm:shadow-2xl"
        >
          {/* Header */}
          <div className="flex items-center justify-between bg-gradient-to-r from-brand to-orange-500 px-4 py-3.5 text-white shadow-sm">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-white/20 backdrop-blur-sm">
                <Sparkles className="h-4 w-4 text-white" />
              </div>
              <div>
                <p className="text-sm font-extrabold tracking-tight">Genie</p>
                {mcpConnected ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-white/20 px-2 py-0.5 text-[10px] font-semibold text-white">
                    <ShieldCheck className="h-3 w-3" /> Connected via MCP
                  </span>
                ) : (
                  <span className="text-[11px] text-white/85">Guardrailed AI ordering</span>
                )}
              </div>
            </div>
            <div className="flex items-center gap-1">
              <button
                onClick={() => {
                  const next = !voiceOut;
                  setVoiceOut(next);
                  if (!next && typeof window !== "undefined" && "speechSynthesis" in window) {
                    window.speechSynthesis.cancel();
                  }
                }}
                title={voiceOut ? "Mute voice replies" : "Speak replies aloud"}
                aria-label={voiceOut ? "Mute voice replies" : "Speak replies aloud"}
                className="rounded-full p-2 text-white/85 transition hover:bg-white/15 hover:text-white"
              >
                {voiceOut ? <Volume2 className="h-4 w-4" /> : <VolumeX className="h-4 w-4" />}
              </button>
              <button
                onClick={handleResetChat}
                title="New chat"
                aria-label="New chat"
                className="rounded-full p-2 text-white/85 transition hover:bg-white/15 hover:text-white"
              >
                <RotateCcw className="h-4 w-4" />
              </button>
              <button
                onClick={() => setGenieOpen(false)}
                aria-label="Close Genie chat"
                className="rounded-full p-2 text-white/85 transition hover:bg-white/15 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
          </div>

          {/* Messages */}
          <div className="flex-1 space-y-3.5 overflow-y-auto px-4 py-4">
            {messages.map((m, i) => (
              <div key={i} className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}>
                {m.tools && m.tools.length > 0 && (
                  <div className="mb-2 w-full max-w-[92%]">
                    <details>
                    <summary className="cursor-pointer text-[11px] text-muted">How I found this</summary>
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {m.tools.map((t, ti) => {
                        const key = `${i}-${t.id || ti}`;
                        const isOpen = expandedTool === key;
                        const done = t.result !== undefined;
                        return (
                          <button
                            key={key}
                            type="button"
                            onClick={() => setExpandedTool(isOpen ? null : key)}
                            className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                              t.error
                                ? "border-red-200 bg-red-50 text-red-700"
                                : isOpen
                                  ? "border-brand bg-brand-soft text-brand"
                                  : "border-zinc-200 bg-white text-zinc-600 hover:border-zinc-300"
                            }`}
                          >
                            {done ? (
                              <Check className="h-3 w-3 text-emerald-600" />
                            ) : (
                              <Loader2 className="h-3 w-3 animate-spin text-brand" />
                            )}
                            <span>{summarizeTool(t)}</span>
                          </button>
                        );
                      })}
                    </div>
                    </details>
                    {m.tools.map((t, ti) => {
                      const key = `${i}-${t.id || ti}`;
                      if (expandedTool !== key) return null;
                      return (
                        <pre
                          key={`${key}-detail`}
                          className="mt-1.5 max-h-36 overflow-auto whitespace-pre-wrap break-words rounded-2xl border border-zinc-200 bg-white p-2.5 font-mono text-[10px] text-zinc-600 shadow-sm"
                        >
                          {JSON.stringify({ tool: t.name, args: t.args, result: t.result ?? "running..." }, null, 2)}
                        </pre>
                      );
                    })}
                  </div>
                )}

                <div
                  className={`max-w-[88%] whitespace-pre-wrap rounded-2xl px-4 py-2.5 text-[13.5px] leading-relaxed shadow-sm ${
                    m.role === "user"
                      ? "rounded-br-sm bg-brand text-white"
                      : "rounded-bl-sm border border-zinc-200/70 bg-white text-ink"
                  }`}
                >
                  {m.text ? (
                    <FormattedText
                      text={m.choices?.some((c) => c.dish) ? m.text.replace(/^\s*\|.*$\n?/gm, "").trim() : m.text}
                    />
                  ) : sending && i === messages.length - 1 ? (
                    <span className="inline-flex items-center gap-1.5 text-muted">
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-brand" /> Finding safe dishes…
                    </span>
                  ) : (
                    ""
                  )}
                </div>
                {i === messages.length - 1 && !sending && m.choices && m.choices.length > 0 && (
                  <div className="mt-2 flex w-full max-w-[88%] flex-col gap-1.5">
                    {m.choices.map((c) => (
                      <button
                        key={c.label}
                        type="button"
                        onClick={() => sendMessage(c.send)}
                        className="min-h-[44px] rounded-xl border border-brand/40 bg-white px-3 py-2 text-left text-[13px] font-semibold text-brand hover:bg-brand-soft"
                      >
                        {c.dish ? (
                          <span className="flex items-center justify-between gap-3">
                            <span className="min-w-0">
                              <span className="block text-ink">{c.dish.name}</span>
                              <span className="block text-[11px] font-normal text-muted">{c.dish.restaurant}</span>
                              <span className="block text-[11px] font-normal text-muted">
                                ★ {c.dish.rating}, {c.dish.eta_minutes} min
                              </span>
                              {c.swap && <span className="block text-[11px] text-red-700">Replaces your cart</span>}
                            </span>
                            <span className="shrink-0 text-right">
                              <span className="block text-sm text-ink">₹{c.dish.price}</span>
                              <span className="mt-1 inline-block rounded-full bg-brand px-3 py-1 text-[11px] text-white">Add</span>
                            </span>
                          </span>
                        ) : (
                          c.label
                        )}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
            <div ref={endRef} />
          </div>

          {/* Live Order Tracking (SSE) */}
          {liveOrder && (
            <div className="mx-3 mb-2 flex items-center justify-between gap-2 rounded-2xl border border-emerald-200 bg-emerald-50/80 px-3 py-2 text-xs shadow-sm">
              <div className="flex items-center gap-2 min-w-0">
                <Clock className="h-3.5 w-3.5 shrink-0 text-emerald-700" />
                <span className="truncate font-semibold text-emerald-900">
                  Order {liveOrder.order_id} · ₹{liveOrder.total}
                </span>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <span className="rounded-full bg-emerald-600 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-white">
                  {liveOrder.status.replace(/_/g, " ")}
                </span>
                <Link
                  href="/orders"
                  onClick={() => setGenieOpen(false)}
                  className="text-[11px] font-semibold text-emerald-800 hover:underline"
                >
                  Track
                </Link>
                <button
                  type="button"
                  onClick={() => {
                    setLiveOrder(null);
                    setActiveOrderId(null);
                  }}
                  aria-label="Dismiss order status"
                  className="rounded-full p-0.5 text-emerald-700 hover:bg-emerald-100"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          )}

          {/* Live Cart Preview Card */}
          {cart.items.length > 0 && (
            <div className="mx-3 mb-2 rounded-2xl border border-orange-200/80 bg-white p-3 shadow-card">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-1.5 text-xs font-bold text-ink">
                    <ShoppingBag className="h-3.5 w-3.5 shrink-0 text-brand" />
                    <span className="truncate">
                      {cart.items.map((it) => `${it.quantity || 1}× ${it.name}`).join(", ")}
                    </span>
                  </div>
                  <p className="mt-0.5 text-[11px] text-muted">
                    Total <strong className="text-ink">₹{cart.total}</strong>
                    {cart.eta_minutes ? ` · ETA ~${cart.eta_minutes} min` : ""}
                  </p>
                </div>
                <Link
                  href="/cart"
                  onClick={() => setGenieOpen(false)}
                  className="shrink-0 text-[11px] font-semibold text-brand hover:underline"
                >
                  Cart
                </Link>
              </div>

              {cart.items.length === 1 && (
                <div className="mt-2 flex items-center gap-3 text-sm font-bold text-ink">
                  <span className="text-xs font-medium text-muted">Quantity</span>
                  {[-1, 1].map((step) => {
                    const next = (cart.items[0].quantity || 1) + step;
                    return (
                      <button
                        key={step}
                        type="button"
                        aria-label={step > 0 ? "Add one" : "Remove one"}
                        disabled={sending || next < 1}
                        onClick={() => sendMessage(`make it ${next}`)}
                        className={`h-9 w-9 rounded-full border border-zinc-200 disabled:opacity-40 ${step > 0 ? "order-3" : "order-1"}`}
                      >
                        {step > 0 ? "+" : "−"}
                      </button>
                    );
                  })}
                  <span className="order-2">{cart.items[0].quantity || 1}</span>
                </div>
              )}

              <div className="mt-2.5 flex items-center gap-2">
                <button
                  onClick={() => sendMessage("yes")}
                  disabled={sending || rejecting}
                  className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-emerald-600 px-3 py-2 text-xs font-bold text-white transition hover:bg-emerald-700 disabled:opacity-50"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" /> Confirm order
                </button>
                <button
                  onClick={handleReject}
                  disabled={sending || rejecting}
                  className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-bold text-red-700 transition hover:bg-red-100 disabled:opacity-50"
                >
                  <XCircle className="h-3.5 w-3.5" /> Clear cart
                </button>
              </div>
            </div>
          )}

          {/* Quick prompts */}
          <div className={`no-scrollbar ${messages.length > 1 ? "hidden" : "flex"} gap-1.5 overflow-x-auto border-t border-zinc-200/70 bg-white px-3 py-2`}>
            {[
              "Spicy veg under ₹300",
              "Light dinner under ₹350",
              "Kuch healthy suggest karo",
            ].map((p) => (
              <button
                key={p}
                onClick={() => sendMessage(p)}
                className="shrink-0 rounded-full border border-zinc-200 bg-zinc-50 px-3 py-1 text-[11px] font-medium text-zinc-700 transition hover:border-brand hover:bg-brand-soft hover:text-brand"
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
            className="flex items-center gap-2 border-t border-zinc-100 bg-white p-3"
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
