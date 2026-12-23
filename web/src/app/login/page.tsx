"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ShieldCheck } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/AppProvider";

export default function LoginPage() {
  const { refreshUser } = useApp();
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "signup" | "forgot">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [diet, setDiet] = useState("veg");
  const [allergens, setAllergens] = useState("");
  const [budget, setBudget] = useState(500);
  const [address, setAddress] = useState("");
  const [otpStep, setOtpStep] = useState(false);
  const [otpCode, setOtpCode] = useState("");
  const [otpHint, setOtpHint] = useState("");
  const [resendCooldown, setResendCooldown] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (resendCooldown <= 0) return;
    const t = setTimeout(() => setResendCooldown((c) => c - 1), 1000);
    return () => clearTimeout(t);
  }, [resendCooldown]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const exchange = params.get("exchange");
    const errParam = params.get("error");
    if (errParam) setError("Google sign-in was cancelled or failed.");
    if (!exchange) return;
    setBusy(true);
    apiFetch<{ ok: boolean; onboarding: boolean }>("/api/auth/exchange", {
      method: "POST",
      body: JSON.stringify({ code: exchange }),
    })
      .then(async (d) => {
        await refreshUser();
        router.replace(d.onboarding ? "/profile?onboarding=1" : "/");
      })
      .catch((e: any) => {
        setError(e.message || "Google sign-in failed");
        setBusy(false);
      });
  }, [refreshUser, router]);

  const sendOtp = async () => {
    if (mode === "signup") {
      const res = await apiFetch<{ sent: boolean; delivery: string; demo_otp?: string }>("/api/signup/send-otp", {
        method: "POST",
        body: JSON.stringify({
          email,
          password,
          profile: {
            city,
            diet,
            allergens: allergens.split(",").map((s) => s.trim()).filter(Boolean),
            budget: Number(budget) || 500,
            address: address.trim() || null,
          },
        }),
      });
      setOtpStep(true);
      setResendCooldown(30);
      setOtpHint(
        res.delivery === "email"
          ? "A 6-digit verification code has been sent to your email."
          : `Email delivery is in demo mode. Use OTP: ${res.demo_otp}`
      );
    } else if (mode === "forgot") {
      const res = await apiFetch<{ sent: boolean; delivery: string; demo_otp?: string }>("/api/auth/forgot-password/send-otp", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      setOtpStep(true);
      setResendCooldown(30);
      setOtpHint(
        res.delivery === "email"
          ? "A 6-digit password reset code has been sent to your email."
          : `Email delivery is in demo mode. Use OTP: ${res.demo_otp}`
      );
    }
  };

  const handleResend = async () => {
    if (resendCooldown > 0 || busy) return;
    setBusy(true);
    setError("");
    try {
      await sendOtp();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (mode === "login") {
        await apiFetch("/api/login", { method: "POST", body: JSON.stringify({ email, password }) });
        await refreshUser();
        router.push("/");
      } else if (!otpStep) {
        await sendOtp();
      } else if (mode === "signup") {
        await apiFetch("/api/signup/verify-otp", {
          method: "POST",
          body: JSON.stringify({ email, otp: otpCode }),
        });
        await refreshUser();
        router.push("/");
      } else if (mode === "forgot") {
        if (password !== confirmPassword) {
          throw new Error("Passwords do not match");
        }
        await apiFetch("/api/auth/forgot-password/reset", {
          method: "POST",
          body: JSON.stringify({ email, otp: otpCode, password }),
        });
        await refreshUser();
        router.push("/");
      }
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleDemo = async () => {
    setBusy(true);
    setError("");
    try {
      await apiFetch("/api/auth/demo", { method: "POST" });
      await refreshUser();
      router.push("/");
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <div className="rounded-[2rem] border border-zinc-100 bg-white p-8 shadow-card">
        <div className="mb-6 text-center">
          <h1 className="text-2xl font-extrabold text-ink">
            {mode === "login"
              ? "Welcome back"
              : mode === "signup"
                ? "Create your Twiggy account"
                : "Reset your password"}
          </h1>
          <p className="mt-1 text-xs text-muted">
            Safe ordering with HttpOnly sessions, PKCE sign-in, and code-enforced guardrails.
          </p>
        </div>

        {/* Google OIDC PKCE */}
        <a
          href="/api/auth/google/start"
          className="flex w-full items-center justify-center gap-2.5 rounded-full border border-zinc-200 bg-white px-5 py-3 text-sm font-semibold text-ink transition hover:bg-zinc-50"
        >
          <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
            <path fill="#4285F4" d="M23.52 12.27c0-.85-.08-1.68-.22-2.48H12v4.69h6.46c-.28 1.48-1.12 2.74-2.38 3.58v2.97h3.85c2.25-2.07 3.59-5.12 3.59-8.76z"/>
            <path fill="#34A853" d="M12 24c3.24 0 5.95-1.07 7.93-2.91l-3.85-2.97c-1.07.72-2.44 1.15-4.08 1.15-3.13 0-5.78-2.11-6.73-4.96H1.29v3.07A12 12 0 0 0 12 24z"/>
            <path fill="#FBBC05" d="M5.27 14.31A7.2 7.2 0 0 1 4.9 12c0-.8.14-1.58.37-2.31V6.62H1.29A12 12 0 0 0 0 12c0 1.94.46 3.77 1.29 5.38l3.98-3.07z"/>
            <path fill="#EA4335" d="M12 4.75c1.76 0 3.34.61 4.58 1.8l3.44-3.44C17.95 1.19 15.24 0 12 0A12 12 0 0 0 1.29 6.62l3.98 3.07C6.22 6.86 8.87 4.75 12 4.75z"/>
          </svg>
          Continue with Google
        </a>
        <p className="mt-2 text-center text-[11px] text-muted">
          Scopes: <code>openid email profile</code> only. No Gmail access.
        </p>

        <div className="my-5 flex items-center gap-3 text-xs text-zinc-400">
          <div className="h-px flex-1 bg-zinc-200" /> OR <div className="h-px flex-1 bg-zinc-200" />
        </div>

        {error && (
          <div className="mb-4 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3.5">
          <div>
            <label className="mb-1 block text-xs font-semibold text-zinc-700">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-xl border border-zinc-200 bg-zinc-50 px-3.5 py-2.5 text-sm outline-none focus:border-brand focus:bg-white"
            />
          </div>
          {(mode !== "forgot" || otpStep) && (
            <div>
              <div className="mb-1 flex items-center justify-between">
                <label className="block text-xs font-semibold text-zinc-700">
                  {mode === "forgot" ? "New password (8+ chars)" : "Password"}
                </label>
                {mode === "login" && (
                  <button
                    type="button"
                    onClick={() => {
                      setMode("forgot");
                      setOtpStep(false);
                      setOtpCode("");
                      setOtpHint("");
                      setPassword("");
                      setConfirmPassword("");
                      setError("");
                    }}
                    className="text-xs font-semibold text-brand hover:underline"
                  >
                    Forgot password?
                  </button>
                )}
              </div>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-zinc-200 bg-zinc-50 px-3.5 py-2.5 text-sm outline-none focus:border-brand focus:bg-white"
              />
            </div>
          )}

          {mode === "forgot" && otpStep && (
            <div>
              <label className="mb-1 block text-xs font-semibold text-zinc-700">Confirm new password</label>
              <input
                type="password"
                required
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="w-full rounded-xl border border-zinc-200 bg-zinc-50 px-3.5 py-2.5 text-sm outline-none focus:border-brand focus:bg-white"
              />
            </div>
          )}

          {mode === "signup" && !otpStep && (
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs font-semibold text-zinc-700">City</label>
                <select value={city} onChange={(e) => setCity(e.target.value)} className="w-full rounded-xl border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm">
                  {["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"].map((c) => <option key={c}>{c}</option>)}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-zinc-700">Diet</label>
                <select value={diet} onChange={(e) => setDiet(e.target.value)} className="w-full rounded-xl border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm">
                  <option value="veg">Veg</option><option value="jain">Jain</option><option value="eggetarian">Eggetarian</option><option value="nonveg">Non-Veg</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-zinc-700">Allergens</label>
                <input value={allergens} onChange={(e) => setAllergens(e.target.value)} placeholder="peanut, dairy" className="w-full rounded-xl border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm" />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-zinc-700">Budget (₹)</label>
                <input type="number" value={budget} onChange={(e) => setBudget(Number(e.target.value))} className="w-full rounded-xl border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm" />
              </div>
              <div className="col-span-2">
                <label className="mb-1 block text-xs font-semibold text-zinc-700">Delivery address</label>
                <input value={address} onChange={(e) => setAddress(e.target.value)} placeholder="Indiranagar, Bengaluru" className="w-full rounded-xl border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm" />
              </div>
            </div>
          )}

          {otpStep && (mode === "signup" || mode === "forgot") && (
            <div className="space-y-2 rounded-2xl border border-orange-200 bg-brand-soft p-3.5">
              {otpHint && <p className="text-xs font-medium text-ink">{otpHint}</p>}
              <div>
                <label className="mb-1 block text-xs font-semibold text-zinc-700">6-digit Email OTP</label>
                <input
                  type="text"
                  inputMode="numeric"
                  required
                  maxLength={6}
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value)}
                  placeholder="Enter 6-digit OTP"
                  className="w-full rounded-xl border border-zinc-200 bg-white px-3.5 py-2.5 text-sm tracking-widest outline-none focus:border-brand"
                />
              </div>
              <div className="flex items-center justify-between pt-1">
                <button
                  type="button"
                  onClick={() => { setOtpStep(false); setOtpCode(""); setError(""); }}
                  className="text-xs font-semibold text-zinc-600 hover:underline"
                >
                  ← Edit {mode === "forgot" ? "email" : "details"}
                </button>
                <button
                  type="button"
                  onClick={handleResend}
                  disabled={resendCooldown > 0 || busy}
                  className="text-xs font-bold text-brand hover:underline disabled:text-zinc-400 disabled:no-underline"
                >
                  {resendCooldown > 0 ? `Resend OTP in ${resendCooldown}s` : "Resend OTP"}
                </button>
              </div>
            </div>
          )}

          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-full bg-brand px-5 py-3 text-sm font-bold text-white shadow-float hover:bg-brand-dark disabled:opacity-50"
          >
            {mode === "login"
              ? "Sign in"
              : mode === "signup"
                ? otpStep ? "Verify & create account" : "Send verification OTP"
                : otpStep ? "Reset password & sign in" : "Send reset OTP"}
          </button>
        </form>

        <button
          onClick={handleDemo}
          disabled={busy}
          className="mt-3 flex w-full items-center justify-center gap-1.5 rounded-full bg-zinc-100 px-5 py-2.5 text-xs font-bold text-ink hover:bg-zinc-200"
        >
          <ShieldCheck className="h-3.5 w-3.5 text-brand" /> Try instant demo account
        </button>

        <p className="mt-5 text-center text-xs text-muted">
          {mode === "login" ? "New to Twiggy?" : "Already have an account?"}{" "}
          <button
            type="button"
            onClick={() => {
              setMode(mode === "login" ? "signup" : "login");
              setOtpStep(false);
              setOtpCode("");
              setError("");
            }}
            className="font-bold text-brand hover:underline"
          >
            {mode === "login" ? "Create account" : "Sign in"}
          </button>
        </p>
      </div>
    </div>
  );
}
