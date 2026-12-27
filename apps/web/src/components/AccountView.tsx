import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { Observation, User, WearableConnection } from "@youthcraft/core";
import { Edit3, LogOut, Shield, Watch } from "lucide-react";
import { api } from "../lib/api";

interface AccountViewProps {
  user: User;
  onUserUpdated: (user: User) => void;
  onLogout: () => void;
}

export function AccountView({ user, onUserUpdated, onLogout }: AccountViewProps) {
  const qc = useQueryClient();
  const [displayName, setDisplayName] = useState(user.display_name);
  const [sex, setSex] = useState<"male" | "female" | "other">(user.sex ?? "male");
  const [dob, setDob] = useState(user.date_of_birth ?? "");
  const [timezone, setTimezone] = useState(user.timezone);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [editingObs, setEditingObs] = useState<Observation | null>(null);
  const [editVal, setEditVal] = useState("");
  const [editReason, setEditReason] = useState("");

  const connsQ = useQuery({ queryKey: ["connections"], queryFn: () => api.listConnections() });
  const wCatQ = useQuery({ queryKey: ["wearable-catalog"], queryFn: () => api.wearableCatalog() });
  const wObsQ = useQuery({ queryKey: ["wearable-obs"], queryFn: () => api.listWearableObservations() });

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

  async function toggleGroup(conn: WearableConnection, groupId: string) {
    const next = !(conn.settings.enabled_groups[groupId] ?? true);
    await api.updateConnectionSettings(conn.id, {
      enabled_groups: { ...conn.settings.enabled_groups, [groupId]: next },
    });
    await qc.invalidateQueries({ queryKey: ["connections"] });
  }

  async function toggleAutoFill(conn: WearableConnection) {
    await api.updateConnectionSettings(conn.id, {
      auto_fill_missions: !conn.settings.auto_fill_missions,
    });
    await qc.invalidateQueries({ queryKey: ["connections"] });
  }

  async function saveObsCorrection(e: React.FormEvent) {
    e.preventDefault();
    if (!editingObs) return;
    await api.correctObservation(editingObs.id, {
      value: editVal,
      reason: editReason || "Edited synced watch reading",
    });
    setEditingObs(null);
    setEditReason("");
    await qc.invalidateQueries({ queryKey: ["wearable-obs"] });
    await qc.invalidateQueries({ queryKey: ["score-current"] });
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

      {/* Connected Devices & Synced Watch/Phone Settings */}
      <div className="bg-white border border-yc-line rounded-2xl shadow-sm p-6 space-y-4">
        <h3 className="text-sm font-semibold text-yc-ink flex items-center gap-2">
          <Watch className="w-4 h-4 text-brand-700" />
          Connected Watches &amp; Phone Sync
        </h3>
        {(connsQ.data ?? []).filter((c) => c.status === "active").length === 0 ? (
          <p className="text-xs text-yc-muted">
            No Android device connected yet. Install the YouthCraft Android Sync APK, sign in, and grant Health Connect permissions to sync watch &amp; phone stats here.
          </p>
        ) : (
          (connsQ.data ?? [])
            .filter((c) => c.status === "active")
            .map((conn) => (
              <div key={conn.id} className="rounded-xl border border-yc-line p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div>
                    <p className="font-semibold text-yc-ink">{conn.device_label}</p>
                    <p className="text-yc-muted">
                      {conn.last_synced_at
                        ? `Last synced ${new Date(conn.last_synced_at).toLocaleString()} (${conn.last_record_count} new)`
                        : "Connected — awaiting first sync"}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={async () => {
                      await api.revokeConnection(conn.id);
                      await qc.invalidateQueries({ queryKey: ["connections"] });
                    }}
                    className="px-2.5 py-1 rounded-lg border border-rose-200 text-rose-700 hover:bg-rose-50 font-medium"
                  >
                    Revoke
                  </button>
                </div>

                <label className="flex items-center justify-between text-xs py-1.5 border-t border-slate-100">
                  <span className="text-yc-ink font-medium">Auto-fill matching Mission check-ins</span>
                  <input
                    type="checkbox"
                    checked={conn.settings.auto_fill_missions}
                    onChange={() => toggleAutoFill(conn)}
                    className="rounded border-slate-300 text-brand-700"
                  />
                </label>

                <div className="flex flex-wrap gap-2">
                  {(wCatQ.data?.groups ?? []).map((g) => {
                    const on = conn.settings.enabled_groups[g.id] ?? true;
                    return (
                      <button
                        key={g.id}
                        type="button"
                        onClick={() => toggleGroup(conn, g.id)}
                        className={`px-3 py-1 rounded-full text-[11px] font-semibold border transition ${
                          on
                            ? "bg-yc-mint border-brand-200 text-brand-800"
                            : "bg-slate-50 border-slate-200 text-slate-400"
                        }`}
                      >
                        {on ? "✓ " : ""}{g.name}
                      </button>
                    );
                  })}
                </div>
              </div>
            ))
        )}

        {/* View & Edit Synced Data */}
        <div className="pt-2 border-t border-slate-100">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-yc-muted mb-2">
            Synced Watch &amp; Phone Data ({wObsQ.data?.length ?? 0})
          </h4>
          {(wObsQ.data ?? []).length === 0 ? (
            <p className="text-xs text-yc-muted">No synced wearable readings yet.</p>
          ) : (
            <div className="overflow-x-auto border border-yc-line rounded-xl">
              <table className="w-full text-xs">
                <thead className="bg-slate-50 text-yc-muted border-b border-yc-line">
                  <tr>
                    <th className="text-left px-3 py-2 font-medium">Metric</th>
                    <th className="text-left px-2 py-2 font-medium">Value</th>
                    <th className="text-left px-2 py-2 font-medium">Source</th>
                    <th className="text-left px-2 py-2 font-medium">Date</th>
                    <th className="px-2 py-2 w-12" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(wObsQ.data ?? []).slice(0, 50).map((o) => (
                    <tr key={o.id}>
                      <td className="px-3 py-2 font-medium text-yc-ink">{o.metric_id}</td>
                      <td className="px-2 py-2 tabular-nums">
                        {o.value} {o.unit_source} <span className="text-slate-400">v{o.revision}</span>
                      </td>
                      <td className="px-2 py-2 text-yc-muted truncate max-w-[140px]">{o.source_name}</td>
                      <td className="px-2 py-2 text-yc-muted">{o.effective_start_datetime.slice(0, 10)}</td>
                      <td className="px-2 py-2 text-right">
                        <button
                          type="button"
                          onClick={() => {
                            setEditingObs(o);
                            setEditVal(o.value);
                            setEditReason("");
                          }}
                          className="text-brand-700 hover:text-brand-900"
                          title="Edit synced reading"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {editingObs && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex items-center justify-center p-4">
          <form
            onSubmit={saveObsCorrection}
            className="bg-white rounded-2xl border border-yc-line shadow-xl w-full max-w-sm p-5 space-y-3"
          >
            <h4 className="font-semibold text-sm text-yc-ink">Edit {editingObs.metric_id}</h4>
            <p className="text-xs text-yc-muted">
              Appends a new audited revision without overwriting the original watch reading.
            </p>
            <input
              required
              value={editVal}
              onChange={(e) => setEditVal(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm tabular-nums"
            />
            <input
              required
              value={editReason}
              onChange={(e) => setEditReason(e.target.value)}
              placeholder="Reason for edit"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setEditingObs(null)}
                className="px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-medium"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="px-3 py-1.5 rounded-lg bg-brand-700 text-white text-xs font-medium"
              >
                Save Revision
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
