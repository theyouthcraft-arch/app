import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Award, RotateCcw } from "lucide-react";
import { api } from "../lib/api";

export function DoneDustedView() {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["missions"],
    queryFn: () => api.missions(),
  });

  async function restore(actionId: string) {
    await api.setMissionState(actionId, "active");
    await qc.invalidateQueries({ queryKey: ["missions"] });
    await qc.invalidateQueries({ queryKey: ["journey-scorecard"] });
  }

  if (q.isLoading) {
    return <div className="max-w-5xl mx-auto p-6 text-sm text-yc-muted">Loading Done &amp; Dusted…</div>;
  }
  if (q.isError || !q.data) {
    return <div className="max-w-5xl mx-auto p-6 text-sm text-rose-700">Could not load completed missions.</div>;
  }

  const claimed = q.data.items.filter((i) => i.state === "claimed");
  const skipped = q.data.items.filter((i) => i.state === "skipped");
  const sc = q.data.scorecard;

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 py-6 space-y-5">
      <div
        className="rounded-3xl p-6 text-white shadow-md flex flex-wrap items-center justify-between gap-4"
        style={{ background: "linear-gradient(140deg, #174f40, #1e8063)" }}
      >
        <div>
          <p className="text-xs font-bold uppercase tracking-widest text-yc-lime">Done &amp; Dusted</p>
          <h1 className="text-2xl font-bold tracking-tight mt-1">Claimed Life-days &amp; completed habits</h1>
          <p className="text-sm text-white/80 mt-1">
            Change your mind anytime — tap <b>Start tracking again</b> to move a habit back to Missions.
          </p>
        </div>
        <div className="bg-white/10 rounded-2xl px-5 py-3 text-center">
          <span className="block text-[11px] text-white/75">Total claimed</span>
          <strong className="text-2xl tabular-nums font-bold text-yc-lime">
            {sc.claimed_days.toLocaleString()} d
          </strong>
          <span className="block text-[11px] text-white/75">
            ({sc.life_years_gained.toFixed(2)} Life-years)
          </span>
        </div>
      </div>

      <div className="bg-white border border-yc-line rounded-2xl p-6 shadow-sm">
        <h2 className="text-base font-semibold text-yc-ink flex items-center gap-2 mb-3">
          <Award className="w-4 h-4 text-amber-500" />
          Claimed Actions ({claimed.length})
        </h2>
        {claimed.length === 0 ? (
          <p className="text-sm text-yc-muted">
            No claimed actions yet. Check in on your habits in Missions and claim their Life-days when ready!
          </p>
        ) : (
          <div className="space-y-2.5">
            {claimed.map((it) => (
              <div
                key={it.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50/60 px-4 py-3"
              >
                <div>
                  <p className="text-sm font-semibold text-yc-ink">
                    {it.action} <span className="text-xs font-normal text-yc-muted">({it.subcategory})</span>
                  </p>
                  <p className="text-xs text-emerald-800 font-medium">
                    Claimed {it.claimed_days} Life-days
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => restore(it.id)}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full text-xs font-semibold border border-yc-line bg-white hover:bg-slate-50 text-yc-ink"
                >
                  <RotateCcw className="w-3 h-3" />
                  Start tracking again
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="bg-white border border-yc-line rounded-2xl p-6 shadow-sm">
        <h2 className="text-base font-semibold text-yc-ink mb-3">Not Relevant ({skipped.length})</h2>
        {skipped.length === 0 ? (
          <p className="text-sm text-yc-muted">No skipped actions.</p>
        ) : (
          <div className="space-y-2">
            {skipped.map((it) => (
              <div
                key={it.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-yc-line bg-slate-50 px-4 py-2.5"
              >
                <span className="text-sm text-yc-muted">
                  <b className="text-yc-ink">{it.action}</b> · {it.subcategory}
                </span>
                <button
                  type="button"
                  onClick={() => restore(it.id)}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full text-xs font-semibold border border-yc-line bg-white hover:bg-slate-50 text-yc-ink"
                >
                  <RotateCcw className="w-3 h-3" />
                  Start tracking again
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
