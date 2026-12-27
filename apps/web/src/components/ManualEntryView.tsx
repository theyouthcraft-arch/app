import React, { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { PlusCircle } from "lucide-react";
import { api } from "../lib/api";

interface ManualEntryViewProps {
  onSaved: () => void;
}

export function ManualEntryView({ onSaved }: ManualEntryViewProps) {
  const qc = useQueryClient();
  const catalogQ = useQuery({ queryKey: ["catalog"], queryFn: () => api.catalog() });
  const obsQ = useQuery({ queryKey: ["observations"], queryFn: () => api.listObservations() });

  const [metricId, setMetricId] = useState("hba1c");
  const [value, setValue] = useState("");
  const [unit, setUnit] = useState("%");
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10));
  const [sourceName, setSourceName] = useState("Manual Entry");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const selected = catalogQ.data?.biomarkers.find((b) => b.id === metricId);

  useEffect(() => {
    if (selected && !selected.units.includes(unit)) {
      setUnit(selected.unit);
    }
  }, [metricId, selected]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    setBusy(true);
    try {
      await api.createObservation({
        metric_id: metricId,
        value,
        unit_source: unit,
        effective_start_datetime: `${date}T09:00:00+05:30`,
        source_name: sourceName || "Manual Entry",
        review_status: "approved",
      });
      setValue("");
      setSuccess(`Saved ${selected?.name ?? metricId}. Youth Score updated.`);
      await qc.invalidateQueries({ queryKey: ["observations"] });
      await qc.invalidateQueries({ queryKey: ["score-current"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save observation");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 py-6 grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
      <div className="lg:col-span-5 bg-white border border-slate-200 rounded-2xl shadow-sm p-6">
        <h2 className="text-base font-semibold text-slate-900 mb-1">Add Biomarker Manually</h2>
        <p className="text-xs text-slate-500 mb-4">
          Units are converted deterministically using the UCUM table in the Lean 4 core.
        </p>
        {error && <div className="mb-3 rounded-xl bg-rose-50 border border-rose-200 p-2.5 text-xs text-rose-800">{error}</div>}
        {success && (
          <div className="mb-3 rounded-xl bg-emerald-50 border border-emerald-200 p-2.5 text-xs text-emerald-800 flex items-center justify-between gap-2">
            <span>{success}</span>
            <button type="button" onClick={onSaved} className="font-semibold underline">
              View Score
            </button>
          </div>
        )}
        <form onSubmit={submit} className="space-y-3.5">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Biomarker</label>
            <select
              value={metricId}
              onChange={(e) => setMetricId(e.target.value)}
              className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              {catalogQ.data?.biomarkers.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name} ({b.domain})
                </option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Value</label>
              <input
                required
                value={value}
                onChange={(e) => setValue(e.target.value)}
                placeholder="e.g. 5.4"
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm tabular-nums"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Unit</label>
              <select
                value={unit}
                onChange={(e) => setUnit(e.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                {(selected?.units ?? [unit]).map((u) => (
                  <option key={u} value={u}>
                    {u}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Test Date</label>
              <input
                type="date"
                required
                value={date}
                onChange={(e) => setDate(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Source</label>
              <input
                value={sourceName}
                onChange={(e) => setSourceName(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <button
            type="submit"
            disabled={busy}
            className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-brand-700 hover:bg-brand-800 text-white text-sm font-medium py-2.5 disabled:opacity-60"
          >
            <PlusCircle className="w-4 h-4" />
            {busy ? "Saving…" : "Save Observation"}
          </button>
        </form>
      </div>

      <div className="lg:col-span-7 bg-white border border-slate-200 rounded-2xl shadow-sm p-6">
        <h3 className="text-base font-semibold text-slate-900 mb-3">
          Current Observations ({obsQ.data?.length ?? 0})
        </h3>
        <div className="overflow-x-auto border border-slate-200 rounded-xl">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="text-left px-3 py-2 font-medium">Metric</th>
                <th className="text-left px-2 py-2 font-medium">Raw</th>
                <th className="text-left px-2 py-2 font-medium">Normalized</th>
                <th className="text-left px-2 py-2 font-medium">Date</th>
                <th className="text-left px-2 py-2 font-medium">Rev</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(obsQ.data ?? []).map((o) => (
                <tr key={o.id}>
                  <td className="px-3 py-2 font-medium text-slate-800">{o.metric_id}</td>
                  <td className="px-2 py-2 tabular-nums">
                    {o.value} {o.unit_source}
                  </td>
                  <td className="px-2 py-2 tabular-nums text-brand-700">
                    {o.value_normalized} {o.unit_normalized}
                  </td>
                  <td className="px-2 py-2 text-slate-500">{o.effective_start_datetime.slice(0, 10)}</td>
                  <td className="px-2 py-2 text-slate-400">v{o.revision}</td>
                </tr>
              ))}
              {obsQ.data?.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-3 py-8 text-center text-slate-500">
                    No observations yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
