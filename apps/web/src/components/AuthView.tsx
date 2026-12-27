import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { User } from "@youthcraft/core";
import { ShieldCheck, Sparkles, AlertTriangle } from "lucide-react";
import { api, setStoredToken } from "../lib/api";

interface AuthViewProps {
  onAuthed: (user: User) => void;
}

export function AuthView({ onAuthed }: AuthViewProps) {
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [sex, setSex] = useState<"male" | "female" | "other">("male");
  const [dob, setDob] = useState("");
  const [consentHealth, setConsentHealth] = useState(true);
  const [consentLlm, setConsentLlm] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const cfg = useQuery({
    queryKey: ["auth-config"],
    queryFn: () => api.authConfig(),
  });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const res =
        mode === "login"
          ? await api.login(email, password)
          : await api.signup({
              email,
              password,
              display_name: displayName,
              consent_health_data: consentHealth,
              consent_llm_fallback: consentLlm,
              sex,
              date_of_birth: dob || undefined,
              timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "Asia/Kolkata",
            });
      setStoredToken(res.access_token);
      onAuthed(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setBusy(false);
    }
  }

  async function loginDemo(persona: string) {
    setError(null);
    setBusy(true);
    try {
      const res = await api.demoLogin(persona);
      setStoredToken(res.access_token);
      onAuthed(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Demo login failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className="min-h-screen flex items-center justify-center p-4"
      style={{
        background:
          "radial-gradient(circle at 82% 20%, rgba(217,243,106,.30), transparent 27%), linear-gradient(135deg,#eff8f1 0%,#fbfaf5 62%,#e8f5ee 100%)",
      }}
    >
      <div className="w-full max-w-md">
        <div className="text-center mb-6">
          <div className="inline-flex items-center justify-center w-12 h-12 rounded-2xl bg-brand-700 text-white font-bold text-xl shadow-sm mb-3">
            Y
          </div>
          <h1 className="text-3xl font-bold text-yc-ink tracking-tight">YouthCraft</h1>
          <p className="text-sm text-yc-muted mt-1">
            Craft a Younger You. Gain Life Days.
          </p>
        </div>

        <div className="bg-white border border-slate-200 rounded-2xl shadow-sm p-6">
          <div className="flex rounded-xl bg-slate-100 p-1 mb-5">
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError(null);
              }}
              className={`flex-1 py-2 text-sm font-medium rounded-lg transition ${
                mode === "login" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("signup");
                setError(null);
              }}
              className={`flex-1 py-2 text-sm font-medium rounded-lg transition ${
                mode === "signup" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Create Account
            </button>
          </div>

          {error && (
            <div className="mb-4 rounded-xl bg-rose-50 border border-rose-200 px-3 py-2 text-sm text-rose-800">
              {error}
            </div>
          )}

          <form onSubmit={submit} className="space-y-3.5">
            {mode === "signup" && (
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Full name</label>
                <input
                  type="text"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="Jane Doe"
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
                />
              </div>
            )}

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Password</label>
              <input
                type="password"
                required
                minLength={mode === "signup" ? 8 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
              />
            </div>

            {mode === "signup" && (
              <>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1">Biological sex</label>
                    <select
                      value={sex}
                      onChange={(e) => setSex(e.target.value as "male" | "female" | "other")}
                      className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm bg-white focus:border-brand-600 focus:outline-none"
                    >
                      <option value="male">Male</option>
                      <option value="female">Female</option>
                      <option value="other">Other / Prefer not to say</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1">Date of birth</label>
                    <input
                      type="date"
                      value={dob}
                      onChange={(e) => setDob(e.target.value)}
                      className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-brand-600 focus:outline-none"
                    />
                  </div>
                </div>

                <label className="flex items-start gap-2.5 text-xs text-slate-600 pt-1">
                  <input
                    type="checkbox"
                    checked={consentHealth}
                    onChange={(e) => setConsentHealth(e.target.checked)}
                    className="mt-0.5 rounded border-slate-300 text-brand-700 focus:ring-brand-600"
                  />
                  <span>
                    I explicitly consent to YouthCraft storing and processing my uploaded lab reports locally
                    to compute biomarker insights. (Required)
                  </span>
                </label>

                <label className="flex items-start gap-2.5 text-xs text-slate-600">
                  <input
                    type="checkbox"
                    checked={consentLlm}
                    onChange={(e) => setConsentLlm(e.target.checked)}
                    className="mt-0.5 rounded border-slate-300 text-brand-700 focus:ring-brand-600"
                  />
                  <span>
                    Optional: allow zero-data-retention multimodal LLM fallback if a scanned PDF cannot be read.
                  </span>
                </label>
              </>
            )}

            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-xl bg-brand-700 hover:bg-brand-800 disabled:opacity-60 text-white font-medium text-sm py-2.5 transition shadow-sm"
            >
              {busy ? "Please wait…" : mode === "login" ? "Sign In" : "Create Account"}
            </button>
          </form>

          <div className="mt-5 pt-5 border-t border-slate-200">
            <p className="text-xs font-medium text-slate-500 uppercase tracking-wide mb-2.5 text-center">
              Quick Demo Personas
            </p>
            <div className="grid grid-cols-1 gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => loginDemo("arjun")}
                className="flex items-center justify-between w-full px-3 py-2 rounded-xl border border-slate-200 hover:border-brand-400 hover:bg-brand-50/60 transition text-left"
              >
                <span className="flex items-center gap-2 text-sm font-medium text-slate-800">
                  <Sparkles className="w-4 h-4 text-brand-700" />
                  Arjun Mehta (Demo)
                </span>
                <span className="text-xs text-slate-500">12 verified labs</span>
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => loginDemo("ananya")}
                className="flex items-center justify-between w-full px-3 py-2 rounded-xl border border-slate-200 hover:border-rose-300 hover:bg-rose-50/60 transition text-left"
              >
                <span className="flex items-center gap-2 text-sm font-medium text-slate-800">
                  <AlertTriangle className="w-4 h-4 text-rose-600" />
                  Ananya Rao (Demo)
                </span>
                <span className="text-xs text-rose-600 font-medium">Critical alert demo</span>
              </button>
            </div>
            {cfg.data && (
              <p className="mt-3 text-[11px] text-slate-500 flex items-center justify-center gap-1">
                <ShieldCheck className="w-3.5 h-3.5 text-brand-600" />
                {cfg.data.google_enabled ? "Google OAuth enabled" : "Local encrypted storage • JWT auth"}
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
