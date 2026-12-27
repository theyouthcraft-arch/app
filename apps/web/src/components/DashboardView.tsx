import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { BiomarkerScore } from "@youthcraft/core";
import {
  AlertTriangle,
  CheckCircle2,
  Edit3,
  FileText,
  ShieldCheck,
  Upload,
  X,
} from "lucide-react";
import { api } from "../lib/api";

interface DashboardViewProps {
  onNavigate: (tab: "dashboard" | "upload" | "manual" | "account", reportId?: string) => void;
}

const STATUS_STYLES: Record<
  BiomarkerScore["status"],
  { card: string; badge: string }
> = {
  optimal: {
    card: "bg-emerald-50/70 border-emerald-200",
    badge: "bg-emerald-100 text-emerald-800",
  },
  suboptimal: {
    card: "bg-amber-50/70 border-amber-200",
    badge: "bg-amber-100 text-amber-800",
  },
  out_of_range: {
    card: "bg-rose-50/70 border-rose-200",
    badge: "bg-rose-100 text-rose-800",
  },
  critical: {
    card: "bg-rose-100 border-rose-400",
    badge: "bg-rose-600 text-white",
  },
};

export function DashboardView({ onNavigate }: DashboardViewProps) {
  const qc = useQueryClient();
  const [correcting, setCorrecting] = useState<BiomarkerScore | null>(null);
  const [corrVal, setCorrVal] = useState("");
  const [corrUnit, setCorrUnit] = useState("");
  const [corrReason, setCorrReason] = useState("");
  const [corrErr, setCorrErr] = useState<string | null>(null);
  const [corrBusy, setCorrBusy] = useState(false);
  const [showProvenance, setShowProvenance] = useState(false);

  const scoreQ = useQuery({
    queryKey: ["score-current"],
    queryFn: () => api.currentScore(),
  });

  const data = scoreQ.data;

  async function submitCorrection(e: React.FormEvent) {
    e.preventDefault();
    if (!correcting) return;
    setCorrErr(null);
    setCorrBusy(true);
    try {
      await api.correctObservation(correcting.observation_id, {
        value: corrVal,
        unit_source: corrUnit,
        reason: corrReason,
      });
      setCorrecting(null);
      setCorrReason("");
      await qc.invalidateQueries({ queryKey: ["score-current"] });
      await qc.invalidateQueries({ queryKey: ["observations"] });
    } catch (err) {
      setCorrErr(err instanceof Error ? err.message : "Correction failed");
    } finally {
      setCorrBusy(false);
    }
  }

  if (scoreQ.isLoading) {
    return (
      <div className="max-w-6xl mx-auto p-6">
        <div className="animate-pulse grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="h-64 bg-slate-200 rounded-2xl" />
          <div className="lg:col-span-2 h-64 bg-slate-200 rounded-2xl" />
        </div>
      </div>
    );
  }

  if (scoreQ.isError || !data) {
    return (
      <div className="max-w-6xl mx-auto p-6">
        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          Could not load your Youth Score: {scoreQ.error instanceof Error ? scoreQ.error.message : "Unknown error"}
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-6 space-y-5">
      {/* Guaranteed critical-value safety escalation banners */}
      {data.safety_flags.length > 0 && (
        <div className="space-y-2.5" role="alert">
          {data.safety_flags.map((flag) => (
            <div
              key={`${flag.observation_id}-${flag.metric_id}`}
              className="rounded-2xl border-2 border-rose-500 bg-rose-50 p-4 flex items-start gap-3 shadow-sm"
            >
              <AlertTriangle className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
              <div className="text-sm text-rose-900">
                <p className="font-semibold">
                  Critical Lab Value Alert: {flag.name} ({flag.value} {flag.unit})
                  {flag.review_status && flag.review_status !== "approved" && (
                    <span className="ml-2 text-xs font-medium px-2 py-0.5 rounded-full bg-rose-200 text-rose-900">
                      Unverified ({flag.review_status})
                    </span>
                  )}
                </p>
                <p className="mt-0.5 text-rose-800">{flag.message}</p>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Main RFC Figure 2 layout */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* Left: Youth Score Card */}
        <div className="lg:col-span-4 bg-white border border-slate-200 rounded-2xl shadow-sm p-6">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Your Youth Score
            </h2>
            <span
              className={`inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full ${
                data.engine === "lean4"
                  ? "bg-brand-50 text-brand-800 border border-brand-200"
                  : "bg-amber-50 text-amber-800 border border-amber-200"
              }`}
              title={`Engine: ${data.engine} v${data.engine_version} • Catalog ${data.catalog_version}`}
            >
              <ShieldCheck className="w-3 h-3" />
              {data.engine === "lean4" ? "Lean 4 Verified" : "Python Reference"}
            </span>
          </div>

          <div className="mt-4 flex items-baseline gap-2">
            <span className="text-5xl font-bold tabular-nums text-brand-700 tracking-tight">
              {data.youth_score !== null ? data.youth_score : "—"}
            </span>
            <span className="text-lg text-slate-400 font-medium">/ 100</span>
          </div>

          {data.domains.length > 0 ? (
            <div className="mt-5 space-y-3">
              {data.domains.map((d) => (
                <div key={d.domain}>
                  <div className="flex items-center justify-between text-xs mb-1">
                    <span className="font-medium text-slate-700">
                      {d.domain_name} <span className="text-slate-400">({d.count})</span>
                    </span>
                    <span className="font-semibold tabular-nums text-slate-900">{d.score}</span>
                  </div>
                  <div className="h-2 rounded-full bg-slate-100 overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all ${
                        d.score >= 85 ? "bg-emerald-500" : d.score >= 65 ? "bg-amber-500" : "bg-rose-500"
                      }`}
                      style={{ width: `${Math.max(4, Math.min(100, d.score))}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="mt-4 text-sm text-slate-500">
              No verified labs yet. Upload a PDF blood report or add values manually to compute your score.
            </p>
          )}

          <div className="mt-6 pt-4 border-t border-slate-100 flex flex-col gap-2 text-xs text-slate-600">
            <div className="flex items-center justify-between">
              <span>Based on {data.verified_lab_count} verified labs</span>
              <span className="text-slate-400">{data.excluded.length} excluded</span>
            </div>
            <button
              type="button"
              onClick={() => setShowProvenance(true)}
              className="text-brand-700 hover:text-brand-800 font-medium text-left inline-flex items-center gap-1"
            >
              <FileText className="w-3.5 h-3.5" />
              View Provenance &amp; Engine Audit
            </button>
          </div>
        </div>

        {/* Right: Key Biomarker Insights */}
        <div className="lg:col-span-8 bg-white border border-slate-200 rounded-2xl shadow-sm p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-slate-900">
              Key Biomarker Insights <span className="text-slate-400 font-normal">(Byomap-Style Breakdown)</span>
            </h2>
            <button
              type="button"
              onClick={() => onNavigate("upload")}
              className="inline-flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded-lg bg-brand-50 text-brand-800 hover:bg-brand-100 transition"
            >
              <Upload className="w-3.5 h-3.5" />
              Upload PDF
            </button>
          </div>

          {data.biomarkers.length === 0 ? (
            <div className="border-2 border-dashed border-slate-200 rounded-2xl p-10 text-center">
              <FileText className="w-8 h-8 text-slate-300 mx-auto mb-2" />
              <p className="text-sm font-medium text-slate-700">No scored biomarkers yet</p>
              <p className="text-xs text-slate-500 mt-1 mb-4">
                Upload an Indian lab PDF (Dr. Lal, Thyrocare, Healthians, Tata 1mg, Agilus/SRL) or enter values manually.
              </p>
              <div className="flex items-center justify-center gap-2">
                <button
                  type="button"
                  onClick={() => onNavigate("upload")}
                  className="px-4 py-2 rounded-xl bg-brand-700 text-white text-sm font-medium hover:bg-brand-800"
                >
                  Upload Report
                </button>
                <button
                  type="button"
                  onClick={() => onNavigate("manual")}
                  className="px-4 py-2 rounded-xl border border-slate-300 text-slate-700 text-sm font-medium hover:bg-slate-50"
                >
                  Manual Entry
                </button>
              </div>
            </div>
          ) : (
            <div className="space-y-3">
              {data.biomarkers.map((b) => {
                const st = STATUS_STYLES[b.status];
                return (
                  <div
                    key={b.observation_id}
                    className={`rounded-xl border p-4 transition ${st.card}`}
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-semibold text-slate-900 text-sm">
                            {b.name}:{" "}
                            <span className="tabular-nums">
                              {b.value} {b.unit}
                            </span>
                          </span>
                          <span className={`text-[11px] font-semibold px-2 py-0.5 rounded-full ${st.badge}`}>
                            {b.status_label}
                          </span>
                        </div>
                        <p className="text-xs text-slate-700 mt-1 leading-relaxed">{b.insight}</p>
                        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mt-2 text-[11px] text-slate-500">
                          <span>Optimal: {b.optimal_range}</span>
                          <span>Ref: {b.reference_range}</span>
                          {b.source_name && <span>Source: {b.source_name}</span>}
                          {b.raw_unit && b.raw_unit !== b.unit && (
                            <span className="text-brand-700">
                              Converted from {b.raw_value} {b.raw_unit}
                            </span>
                          )}
                        </div>
                      </div>

                      <div className="flex items-center gap-1.5 shrink-0">
                        {b.report_id && (
                          <button
                            type="button"
                            onClick={() => onNavigate("upload", b.report_id!)}
                            className="px-2 py-1 rounded-lg text-[11px] font-medium bg-white/80 hover:bg-white border border-slate-200 text-slate-700"
                          >
                            PDF
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => {
                            setCorrecting(b);
                            setCorrVal(b.raw_value ?? b.value);
                            setCorrUnit(b.raw_unit ?? b.unit);
                            setCorrErr(null);
                          }}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-medium bg-white/80 hover:bg-white border border-slate-200 text-slate-700"
                        >
                          <Edit3 className="w-3 h-3" />
                          Correct
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Immutable Observation Correction Modal */}
      {correcting && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-md p-6">
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-semibold text-slate-900">Correct {correcting.name}</h3>
              <button type="button" onClick={() => setCorrecting(null)} className="text-slate-400 hover:text-slate-600">
                <X className="w-5 h-5" />
              </button>
            </div>
            <p className="text-xs text-slate-500 mb-4">
              Observations are immutable: submitting creates a new revision and preserves the original for auditability.
            </p>
            {corrErr && (
              <div className="mb-3 rounded-xl bg-rose-50 border border-rose-200 p-2.5 text-xs text-rose-800">
                {corrErr}
              </div>
            )}
            <form onSubmit={submitCorrection} className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Value</label>
                  <input
                    required
                    value={corrVal}
                    onChange={(e) => setCorrVal(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm tabular-nums"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Unit</label>
                  <input
                    required
                    value={corrUnit}
                    onChange={(e) => setCorrUnit(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Reason for correction</label>
                <input
                  required
                  minLength={2}
                  value={corrReason}
                  onChange={(e) => setCorrReason(e.target.value)}
                  placeholder="e.g. Fixed decimal point from original PDF"
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setCorrecting(null)}
                  className="px-4 py-2 rounded-xl border border-slate-300 text-sm font-medium text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={corrBusy}
                  className="px-4 py-2 rounded-xl bg-brand-700 hover:bg-brand-800 text-white text-sm font-medium disabled:opacity-60"
                >
                  {corrBusy ? "Saving…" : "Append Revision"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Provenance & Audit Modal */}
      {showProvenance && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-2xl max-h-[85vh] overflow-auto p-6">
            <div className="flex items-center justify-between mb-4">
              <h3 className="font-semibold text-slate-900">Score Provenance &amp; Engine Audit</h3>
              <button type="button" onClick={() => setShowProvenance(false)} className="text-slate-400 hover:text-slate-600">
                <X className="w-5 h-5" />
              </button>
            </div>
            <dl className="grid grid-cols-2 gap-3 text-xs bg-slate-50 rounded-xl p-4 border border-slate-200 mb-4">
              <div>
                <dt className="text-slate-500">Score Run ID</dt>
                <dd className="font-mono text-slate-900 truncate">{data.score_run_id}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Scoring Engine</dt>
                <dd className="font-medium text-slate-900">
                  {data.engine} v{data.engine_version}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Catalog Version</dt>
                <dd className="font-medium text-slate-900">{data.catalog_version}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Computed At</dt>
                <dd className="text-slate-900">{new Date(data.as_of).toLocaleString()}</dd>
              </div>
            </dl>
            <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
              Contributing Observations ({data.contributing_observation_ids.length})
            </h4>
            <ul className="space-y-1.5 mb-4 text-xs">
              {data.biomarkers.map((b) => (
                <li key={b.observation_id} className="flex items-center justify-between border border-slate-100 rounded-lg px-3 py-1.5">
                  <span className="flex items-center gap-1.5 text-slate-800">
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                    {b.name}: {b.value} {b.unit}
                  </span>
                  <span className="text-slate-400 font-mono text-[10px]">{b.raw_payload_reference}</span>
                </li>
              ))}
            </ul>
            {data.excluded.length > 0 && (
              <>
                <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
                  Excluded Observations ({data.excluded.length})
                </h4>
                <ul className="space-y-1 text-xs">
                  {data.excluded.map((e) => (
                    <li key={e.observation_id} className="flex items-center justify-between bg-slate-50 rounded-lg px-3 py-1.5">
                      <span className="font-mono text-slate-600">{e.observation_id.slice(0, 12)}…</span>
                      <span className="text-amber-700 font-medium">{e.reason}</span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
