import React, { useState } from "react";
import type { User } from "@youthcraft/core";
import { LogOut, Shield } from "lucide-react";
import { api } from "../lib/api";

interface AccountViewProps {
  user: User;
  onUserUpdated: (user: User) => void;
  onLogout: () => void;
}

export function AccountView({ user, onUserUpdated, onLogout }: AccountViewProps) {
  const [displayName, setDisplayName] = useState(user.display_name);
  const [sex, setSex] = useState<"male" | "female" | "other">(user.sex ?? "male");
  const [dob, setDob] = useState(user.date_of_birth ?? "");
  const [timezone, setTimezone] = useState(user.timezone);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setSaved(false);
    try {
      const updated = await api.updateProfile({
        display_name: displayName,
        sex,
        date_of_birth: dob || null,
        timezone,
      });
      onUserUpdated(updated);
      setSaved(true);
    } finally {
      setBusy(false);
    }
  }

  async function toggleLlmConsent() {
    const next = !user.consents.llm_pdf_fallback;
    const updated = await api.updateConsent("llm_pdf_fallback", next);
    onUserUpdated(updated);
  }

  return (
    <div className="max-w-2xl mx-auto px-4 sm:px-6 py-6 space-y-5">
      <div className="bg-white border border-slate-200 rounded-2xl shadow-sm p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Account &amp; Baseline Profile</h2>
            <p className="text-xs text-slate-500">{user.email}</p>
          </div>
          <button
            type="button"
            onClick={onLogout}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <LogOut className="w-3.5 h-3.5" />
            Sign Out
          </button>
        </div>

        <form onSubmit={save} className="space-y-3.5">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Display Name</label>
            <input
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Biological Sex</label>
              <select
                value={sex}
                onChange={(e) => setSex(e.target.value as "male" | "female" | "other")}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="male">Male</option>
                <option value="female">Female</option>
                <option value="other">Other</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Date of Birth</label>
              <input
                type="date"
                value={dob}
                onChange={(e) => setDob(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Timezone (IANA)</label>
            <input
              value={timezone}
              onChange={(e) => setTimezone(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div className="flex items-center gap-3 pt-1">
            <button
              type="submit"
              disabled={busy}
              className="px-4 py-2 rounded-xl bg-brand-700 hover:bg-brand-800 text-white text-sm font-medium"
            >
              {busy ? "Saving…" : "Save Profile"}
            </button>
            {saved && <span className="text-xs text-emerald-700 font-medium">Profile saved.</span>}
          </div>
        </form>
      </div>

      <div className="bg-white border border-slate-200 rounded-2xl shadow-sm p-6">
        <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2 mb-3">
          <Shield className="w-4 h-4 text-brand-700" />
          Consent Records (Append-Only Audit Log)
        </h3>
        <div className="space-y-3 text-xs">
          <div className="flex items-center justify-between py-2 border-b border-slate-100">
            <div>
              <p className="font-medium text-slate-800">Health Data Processing</p>
              <p className="text-slate-500">Required to store lab reports and compute your Youth Score.</p>
            </div>
            <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-medium">
              {user.consents.health_data_processing ? "Granted" : "Not Granted"}
            </span>
          </div>
          <div className="flex items-center justify-between py-2">
            <div>
              <p className="font-medium text-slate-800">Zero-Data-Retention LLM PDF Fallback</p>
              <p className="text-slate-500">Optional fallback for scanned PDFs when configured with an API key.</p>
            </div>
            <button
              type="button"
              onClick={toggleLlmConsent}
              className={`px-3 py-1 rounded-lg font-medium border transition ${
                user.consents.llm_pdf_fallback
                  ? "bg-brand-50 text-brand-800 border-brand-200"
                  : "bg-white text-slate-600 border-slate-300"
              }`}
            >
              {user.consents.llm_pdf_fallback ? "Enabled" : "Disabled"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
