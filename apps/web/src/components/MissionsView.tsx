import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { MissionItem } from "@youthcraft/core";
import { Award, Ban } from "lucide-react";
import { api } from "../lib/api";

const RATING_STYLE: Record<string, string> = {
  Excellent: "bg-emerald-50 border-emerald-200 text-emerald-900",
  Good: "bg-amber-50 border-amber-200 text-amber-900",
  "Needs action": "bg-rose-50 border-rose-200 text-rose-900",
  Logged: "bg-slate-50 border-slate-200 text-slate-800",
};

export function MissionsView() {
  const qc = useQueryClient();
  const [scope, setScope] = useState<"mine" | "all">("all");
  const [perFilter, setPerFilter] = useState("");
  const [catFilter, setCatFilter] = useState("");
  const [numInputs, setNumInputs] = useState<Record<string, string>>({});
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const q = useQuery({
    queryKey: ["missions"],
    queryFn: () => api.missions(),
  });

  async function checkin(actionId: string, value: number | string) {
    setError(null);
    setBusyId(actionId);
    try {
      const res = await api.checkinMission(actionId, value);
      qc.setQueryData(["journey-scorecard"], res.scorecard);
      await qc.invalidateQueries({ queryKey: ["missions"] });
      await qc.invalidateQueries({ queryKey: ["journey-scorecard"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save check-in. Please try again.");
    } finally {
      setBusyId(null);
    }
  }

  async function changeState(actionId: string, state: "claimed" | "skipped") {
    setError(null);
    setBusyId(actionId);
    try {
      const res = await api.setMissionState(actionId, state);
      qc.setQueryData(["journey-scorecard"], res.scorecard);
      await qc.invalidateQueries({ queryKey: ["missions"] });
      await qc.invalidateQueries({ queryKey: ["journey-scorecard"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update mission. Please try again.");
    } finally {
      setBusyId(null);
    }
  }

  if (q.isLoading) {
    return <div className="max-w-5xl mx-auto p-6 text-sm text-yc-muted">Loading missions…</div>;
  }
  if (q.isError || !q.data) {
    return (
      <div className="max-w-5xl mx-auto p-6">
        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          Failed to load missions.
        </div>
      </div>
    );
  }

  const { items, periods, categories, has_committed, scorecard } = q.data;
  const activeItems = items.filter((it) => it.state === "active");
  const effectiveScope = scope === "mine" && has_committed ? "mine" : "all";
  const filtered = activeItems.filter((it: MissionItem) => {
    if (effectiveScope === "mine" && !it.in_my_missions) return false;
    if (perFilter && it.period !== perFilter) return false;
    if (catFilter && it.category !== catFilter) return false;
    return true;
  });

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 py-6 space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-widest text-brand-700">Mission Tracker</p>
          <h1 className="text-2xl font-bold text-yc-ink tracking-tight mt-0.5">
            Check in with a few taps
          </h1>
          <p className="text-sm text-yc-muted mt-0.5">
            Get instant feedback and build toward claiming your Life-days in Done &amp; Dusted.
          </p>
        </div>
        <div className="flex items-center gap-3 text-xs">
          <div className="bg-white border border-yc-line rounded-xl px-3 py-2 text-center">
            <span className="block text-yc-muted">Still to claim</span>
            <strong className="text-sm tabular-nums text-yc-ink">
              {scorecard.still_to_claim_days.toLocaleString()} d
            </strong>
          </div>
          <div className="bg-yc-mint border border-brand-200 rounded-xl px-3 py-2 text-center">
            <span className="block text-brand-700">Claimed</span>
            <strong className="text-sm tabular-nums text-brand-900">
              {scorecard.claimed_days.toLocaleString()} d
            </strong>
          </div>
        </div>
      </div>

      {error && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      {/* Filters */}
      <div className="bg-white border border-yc-line rounded-2xl p-4 flex flex-wrap items-center gap-3">
        <div className="flex rounded-full bg-slate-100 p-1">
          <button
            type="button"
            disabled={!has_committed}
            onClick={() => setScope("mine")}
            className={`px-3 py-1 rounded-full text-xs font-semibold transition disabled:opacity-40 ${
              effectiveScope === "mine" ? "bg-white text-yc-ink shadow-sm" : "text-yc-muted"
            }`}
          >
            My Missions
          </button>
          <button
            type="button"
            onClick={() => setScope("all")}
            className={`px-3 py-1 rounded-full text-xs font-semibold transition ${
              effectiveScope === "all" ? "bg-white text-yc-ink shadow-sm" : "text-yc-muted"
            }`}
          >
            All Actions ({activeItems.length})
          </button>
        </div>

        <select
          value={perFilter}
          onChange={(e) => setPerFilter(e.target.value)}
          className="rounded-full border border-yc-line bg-white px-3 py-1.5 text-xs font-medium text-yc-ink"
        >
          <option value="">All rhythms</option>
          {periods.map((p) => (
            <option key={p.k} value={p.k}>
              {p.n}
            </option>
          ))}
        </select>

        <select
          value={catFilter}
          onChange={(e) => setCatFilter(e.target.value)}
          className="rounded-full border border-yc-line bg-white px-3 py-1.5 text-xs font-medium text-yc-ink"
        >
          <option value="">All categories</option>
          {categories.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      </div>

      {/* Mission cards */}
      <div className="space-y-3.5">
        {filtered.map((item) => {
          const pct = item.progress_req > 0 ? Math.min(100, Math.round((item.progress_pos / item.progress_req) * 100)) : 0;
          const periodName = periods.find((p) => p.k === item.period)?.n ?? item.period;
          return (
            <div key={item.id} className="bg-white border border-yc-line rounded-2xl p-5 shadow-sm">
              <div className="flex flex-wrap items-start justify-between gap-2 mb-2">
                <div className="flex items-center gap-1.5 flex-wrap">
                  <span className="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-yc-mint text-brand-700">
                    {item.subcategory}
                  </span>
                  <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-slate-100 text-yc-muted">
                    {item.action}
                  </span>
                  <span className="px-2 py-0.5 rounded-full text-[11px] font-medium border border-yc-line text-yc-muted">
                    {periodName}
                  </span>
                </div>
                {item.claim_days > 0 && (
                  <span className="text-xs font-bold text-brand-700 tabular-nums">
                    Claim up to {item.claim_days} Life-days
                  </span>
                )}
              </div>

              <p className="text-[11px] text-yc-muted mb-1">
                {item.question_id} · {item.question_text}
              </p>
              <p className="text-sm font-semibold text-yc-ink mb-3">{item.prompt}</p>

              {/* Controls: single choice OR numeric */}
              {item.options ? (
                <div className="flex flex-wrap gap-2">
                  {item.options.map((opt, idx) => {
                    const selected = item.current_value === idx;
                    return (
                      <button
                        key={opt}
                        type="button"
                        disabled={busyId === item.id}
                        onClick={() => checkin(item.id, idx)}
                        className={`px-3.5 py-2 rounded-xl border text-xs font-semibold transition ${
                          selected
                            ? "border-brand-700 bg-brand-700 text-white"
                            : "border-yc-line bg-white hover:border-brand-400 text-yc-ink"
                        }`}
                      >
                        {opt}
                      </button>
                    );
                  })}
                </div>
              ) : (
                <div className="flex items-center gap-2 max-w-xs">
                  <input
                    type="number"
                    step="any"
                    placeholder={item.current_value != null ? String(item.current_value) : `Enter ${item.unit ?? "value"}`}
                    value={numInputs[item.id] ?? ""}
                    onChange={(e) => setNumInputs((prev) => ({ ...prev, [item.id]: e.target.value }))}
                    className="flex-1 rounded-xl border border-yc-line px-3 py-1.5 text-sm tabular-nums"
                  />
                  <span className="text-xs text-yc-muted">{item.unit}</span>
                  <button
                    type="button"
                    disabled={busyId === item.id || !numInputs[item.id]}
                    onClick={() => checkin(item.id, Number(numInputs[item.id]))}
                    className="px-3.5 py-1.5 rounded-xl bg-brand-700 text-white text-xs font-bold disabled:opacity-50"
                  >
                    Log
                  </button>
                </div>
              )}

              {item.current_rating && (
                <div className={`mt-3 rounded-xl border px-3 py-2 text-xs ${RATING_STYLE[item.current_rating] ?? ""}`}>
                  <b className="mr-1">{item.current_rating}:</b>
                  {item.feedback ?? `Recorded for ${item.period_key}.`}
                </div>
              )}

              <div className="mt-3 pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-3">
                {item.progress_req > 0 ? (
                  <div className="flex-1 min-w-[200px]">
                    <div className="flex items-center justify-between text-[11px] text-yc-muted mb-1">
                      <span>Progress toward Done &amp; Dusted</span>
                      <strong className="tabular-nums text-yc-ink">
                        {item.progress_pos} / {item.progress_req}
                      </strong>
                    </div>
                    <div className="h-1.5 rounded-full bg-slate-100 overflow-hidden">
                      <div className="h-full rounded-full bg-brand-600 transition-all" style={{ width: `${pct}%` }} />
                    </div>
                  </div>
                ) : (
                  <span className="text-[11px] text-yc-muted">Tracking only</span>
                )}

                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    disabled={busyId === item.id}
                    onClick={() => changeState(item.id, "claimed")}
                    className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-full text-xs font-bold transition ${
                      item.ready_to_claim
                        ? "bg-amber-500 hover:bg-amber-600 text-white"
                        : "bg-yc-mint hover:bg-brand-100 text-brand-800 border border-brand-200"
                    }`}
                  >
                    <Award className="w-3.5 h-3.5" />
                    Claim {item.claim_days > 0 ? `${item.claim_days}d` : "Done"}
                  </button>
                  <button
                    type="button"
                    disabled={busyId === item.id}
                    onClick={() => changeState(item.id, "skipped")}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full text-xs font-medium text-yc-muted border border-yc-line hover:bg-slate-50"
                  >
                    <Ban className="w-3 h-3" />
                    Not relevant
                  </button>
                </div>
              </div>
            </div>
          );
        })}
        {filtered.length === 0 && (
          <div className="bg-white border border-yc-line rounded-2xl p-10 text-center text-sm text-yc-muted">
            No active missions match this filter.
          </div>
        )}
      </div>
    </div>
  );
}
