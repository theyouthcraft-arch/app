import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ExternalLink, ArrowRight } from "lucide-react";
import { api } from "../lib/api";

interface QuickScreenViewProps {
  onOpenMissions: () => void;
}

export function QuickScreenView({ onOpenMissions }: QuickScreenViewProps) {
  const qc = useQueryClient();
  const [catFilter, setCatFilter] = useState("");
  const [savingId, setSavingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const q = useQuery({
    queryKey: ["quick-screen"],
    queryFn: () => api.quickScreen(),
  });

  async function saveAnswer(question_id: string, option_index?: number, committed?: boolean) {
    setError(null);
    setSavingId(question_id);
    try {
      const res = await api.answerQuickScreen({ question_id, option_index, committed });
      qc.setQueryData(["journey-scorecard"], res.scorecard);
      await qc.invalidateQueries({ queryKey: ["quick-screen"] });
      await qc.invalidateQueries({ queryKey: ["missions"] });
      await qc.invalidateQueries({ queryKey: ["journey-scorecard"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save your answer. Please try again.");
    } finally {
      setSavingId(null);
    }
  }

  if (q.isLoading) {
    return <div className="max-w-5xl mx-auto p-6 text-sm text-yc-muted">Loading Quick Screen…</div>;
  }
  if (q.isError || !q.data) {
    return (
      <div className="max-w-5xl mx-auto p-6">
        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          Failed to load Quick Screen.
        </div>
      </div>
    );
  }

  const { categories, questions, answers, scorecard } = q.data;
  const visible = catFilter ? questions.filter((item) => item.c === catFilter) : questions;

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 py-6 space-y-5">
      <div
        className="rounded-3xl p-6 text-white shadow-md flex flex-wrap items-center justify-between gap-4"
        style={{ background: "linear-gradient(140deg, #174f40, #1e8063)" }}
      >
        <div>
          <p className="text-xs font-bold uppercase tracking-widest text-yc-lime">Phase 0 • Quick Screen</p>
          <h1 className="text-2xl font-bold tracking-tight mt-1">Your first Life-days estimate</h1>
          <p className="text-sm text-white/80 mt-1">
            Answer 12 high-impact questions (3–5 min), then tap <b>I&rsquo;m in!</b> to commit actions to your Missions.
          </p>
        </div>
        <div className="flex items-center gap-4">
          <div className="bg-white/10 rounded-2xl px-4 py-3 text-center min-w-[115px]">
            <span className="block text-[11px] text-white/75">Potential loss</span>
            <strong className="text-xl tabular-nums font-bold">
              {scorecard.potential_loss_days.toLocaleString()} d
            </strong>
          </div>
          <div className="bg-white/10 rounded-2xl px-4 py-3 text-center min-w-[115px]">
            <span className="block text-[11px] text-white/75">Reclaim up to</span>
            <strong className="text-xl tabular-nums font-bold text-yc-lime">
              {scorecard.reclaimable_days.toLocaleString()} d
            </strong>
          </div>
        </div>
      </div>

      {scorecard.reclaimable_days > 0 ? (
        <div className="rounded-2xl bg-yc-mint border border-brand-200 px-5 py-3.5 text-sm text-yc-ink flex flex-col gap-1">
          <p>
            You can reclaim a total of{" "}
            <b className="tabular-nums">
              {Math.round(scorecard.reclaimable_days).toLocaleString("en-US")} Life-days (
              {(scorecard.reclaimable_years ?? scorecard.reclaimable_days / 365.25).toFixed(2)} years)
            </b>
            , just by taking remedial action.
          </p>
          {scorecard.committed_questions > 0 && (
            <p className="text-brand-800">
              Yes, I am in <b>{scorecard.committed_questions}</b>{" "}
              {scorecard.committed_questions === 1 ? "mission" : "missions"}, Committed to reclaim{" "}
              <b className="tabular-nums">
                {Math.round(scorecard.committed_reclaimable_days ?? 0).toLocaleString("en-US")}
              </b>{" "}
              Lifedays to be saved.
            </p>
          )}
        </div>
      ) : (
        <div className="rounded-2xl bg-white border border-yc-line px-5 py-3 text-sm text-yc-muted">
          Answer the questions below to see how many Life-days you can reclaim by taking remedial action.
        </div>
      )}

      {error && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-1.5 flex-wrap">
          <button
            type="button"
            onClick={() => setCatFilter("")}
            className={`px-3 py-1.5 rounded-full text-xs font-semibold border transition ${
              catFilter === ""
                ? "bg-brand-700 text-white border-brand-700"
                : "bg-white text-yc-muted border-yc-line hover:border-brand-400"
            }`}
          >
            All ({questions.length})
          </button>
          {categories.map((cat) => (
            <button
              key={cat}
              type="button"
              onClick={() => setCatFilter(cat)}
              className={`px-3 py-1.5 rounded-full text-xs font-semibold border transition ${
                catFilter === cat
                  ? "bg-brand-700 text-white border-brand-700"
                  : "bg-white text-yc-muted border-yc-line hover:border-brand-400"
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={onOpenMissions}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-brand-700 hover:bg-brand-800 text-white text-xs font-bold shadow-sm transition"
        >
          Open My Missions ({scorecard.committed_questions})
          <ArrowRight className="w-3.5 h-3.5" />
        </button>
      </div>

      <div className="space-y-4">
        {visible.map((item) => {
          const ans = answers[item.id];
          const selectedIdx = ans?.option_index ?? null;
          const committed = ans?.committed ?? false;
          const loss = selectedIdx !== null ? item.l[selectedIdx] : null;
          const reclaim = selectedIdx !== null ? Math.round(item.r[selectedIdx] * 5) / 10 : null;

          return (
            <div
              key={item.id}
              className={`bg-white border rounded-2xl p-5 shadow-sm transition ${
                committed ? "border-brand-600 ring-1 ring-brand-100" : "border-yc-line"
              }`}
            >
              <div className="flex flex-wrap items-start justify-between gap-2 mb-3">
                <div>
                  <div className="flex items-center gap-1.5 mb-1.5">
                    <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-yc-mint text-brand-700">
                      {item.id}
                    </span>
                    <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-slate-100 text-yc-muted">
                      {item.s}
                    </span>
                  </div>
                  <h3 className="text-base font-semibold text-yc-ink">{item.q}</h3>
                </div>
                <button
                  type="button"
                  disabled={savingId === item.id}
                  onClick={() => saveAnswer(item.id, undefined, !committed)}
                  className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-bold transition ${
                    committed
                      ? "bg-brand-700 text-white"
                      : "bg-yc-mint text-brand-700 hover:bg-brand-100 border border-brand-200"
                  }`}
                >
                  {committed && <Check className="w-3.5 h-3.5" />}
                  {committed ? "I'm in!" : "Commit: I'm in!"}
                </button>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {item.o.map((opt, idx) => {
                  const active = selectedIdx === idx;
                  return (
                    <button
                      key={opt}
                      type="button"
                      disabled={savingId === item.id}
                      onClick={() => saveAnswer(item.id, idx, undefined)}
                      className={`text-left px-3.5 py-2.5 rounded-xl border text-sm transition ${
                        active
                          ? "border-brand-700 bg-brand-50 font-semibold text-yc-ink"
                          : "border-yc-line bg-white hover:border-brand-400 text-yc-muted"
                      }`}
                    >
                      {opt}
                    </button>
                  );
                })}
              </div>

              <div className="mt-3 pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="text-yc-muted">
                  <span className="font-semibold text-yc-ink">Action:</span> {item.a}
                  {item.u && (
                    <a
                      href={item.u}
                      target="_blank"
                      rel="noreferrer"
                      className="ml-2 inline-flex items-center gap-0.5 text-brand-700 hover:underline"
                    >
                      Evidence <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                </div>
                {loss !== null && reclaim !== null && (
                  <div className="flex items-center gap-3 tabular-nums">
                    <span className="text-rose-700 font-medium">Loss: {loss} d</span>
                    <span className="text-emerald-700 font-bold">Reclaim up to: {reclaim} d</span>
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
