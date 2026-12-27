import React, { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ConfirmRowInput, ExtractedRow } from "@youthcraft/core";
import {
  AlertCircle,
  CheckCircle2,
  FileUp,
  Loader2,
  Plus,
  Trash2,
} from "lucide-react";
import { api } from "../lib/api";

interface EditableRow {
  localId: string;
  row_id: string | null;
  action: "approve" | "reject";
  metric_id: string;
  value: string;
  unit: string;
  confidence: number;
  flags: string[];
  needs_review: boolean;
  raw_name: string;
}

interface UploadReviewViewProps {
  initialReportId?: string | null;
  onScoreReady: () => void;
}

export function UploadReviewView({ initialReportId, onScoreReady }: UploadReviewViewProps) {
  const qc = useQueryClient();
  const [activeId, setActiveId] = useState<string | null>(initialReportId ?? null);
  const [uploading, setUploading] = useState(false);
  const [uploadNotice, setUploadNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [rows, setRows] = useState<EditableRow[]>([]);
  const [labName, setLabName] = useState("");
  const [collectedDate, setCollectedDate] = useState("");
  const [confirmBusy, setConfirmBusy] = useState(false);

  const catalogQ = useQuery({
    queryKey: ["catalog"],
    queryFn: () => api.catalog(),
  });

  const reportsQ = useQuery({
    queryKey: ["lab-reports"],
    queryFn: () => api.listReports(),
  });

  const reportQ = useQuery({
    queryKey: ["lab-report", activeId],
    queryFn: () => api.getReport(activeId!),
    enabled: !!activeId,
    refetchInterval: (query) => {
      const st = query.state.data?.status;
      return st === "queued" || st === "processing" ? 1200 : false;
    },
  });

  useEffect(() => {
    if (initialReportId) setActiveId(initialReportId);
  }, [initialReportId]);

  useEffect(() => {
    const rep = reportQ.data;
    if (!rep) return;
    setLabName(rep.lab_name ?? "");
    setCollectedDate(rep.collected_at ? rep.collected_at.slice(0, 10) : new Date().toISOString().slice(0, 10));
    setRows(
      rep.rows.map((r: ExtractedRow) => ({
        localId: r.id,
        row_id: r.id,
        action: "approve",
        metric_id: r.metric_id ?? "",
        value: r.value ?? "",
        unit: r.unit ?? "",
        confidence: r.confidence,
        flags: r.flags,
        needs_review: r.needs_review,
        raw_name: r.raw_name,
      }))
    );
  }, [reportQ.data?.id, reportQ.data?.status]);

  async function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    setUploadNotice(null);
    setUploading(true);
    try {
      const res = await api.uploadReport(file);
      setActiveId(res.report_id);
      if (res.duplicate) {
        setUploadNotice("Duplicate PDF detected (SHA-256 match). Reopened existing report.");
      }
      await qc.invalidateQueries({ queryKey: ["lab-reports"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  }

  function updateRow(localId: string, patch: Partial<EditableRow>) {
    setRows((prev) => prev.map((r) => (r.localId === localId ? { ...r, ...patch } : r)));
  }

  function addMissedRow() {
    const first = catalogQ.data?.biomarkers[0];
    setRows((prev) => [
      ...prev,
      {
        localId: `new-${Date.now()}`,
        row_id: null,
        action: "approve",
        metric_id: first?.id ?? "",
        value: "",
        unit: first?.unit ?? "",
        confidence: 100,
        flags: ["manual_addition"],
        needs_review: true,
        raw_name: "Manual addition",
      },
    ]);
  }

  async function handleConfirm() {
    if (!activeId) return;
    setError(null);
    setConfirmBusy(true);
    try {
      const payloadRows: ConfirmRowInput[] = rows.map((r) => ({
        row_id: r.row_id,
        action: r.action,
        metric_id: r.metric_id || null,
        value: r.value || null,
        unit: r.unit || null,
      }));
      await api.confirmReport(activeId, {
        lab_name: labName || undefined,
        collected_at: collectedDate ? `${collectedDate}T09:00:00+05:30` : undefined,
        rows: payloadRows,
      });
      await qc.invalidateQueries({ queryKey: ["score-current"] });
      await qc.invalidateQueries({ queryKey: ["observations"] });
      await qc.invalidateQueries({ queryKey: ["lab-reports"] });
      await qc.invalidateQueries({ queryKey: ["lab-report", activeId] });
      onScoreReady();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not confirm report");
    } finally {
      setConfirmBusy(false);
    }
  }

  const flaggedCount = rows.filter((r) => r.needs_review && r.action === "approve").length;
  const rep = reportQ.data;
  const bmMap = new Map(catalogQ.data?.biomarkers.map((b) => [b.id, b]) ?? []);

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-5">
      {/* Upload Bar */}
      <div className="bg-white border border-slate-200 rounded-2xl shadow-sm p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Upload PDF Blood Report</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Supports Dr. Lal PathLabs, Thyrocare, Healthians, Tata 1mg, Agilus/SRL, Metropolis &amp; Apollo.
          </p>
        </div>
        <label className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-brand-700 hover:bg-brand-800 text-white text-sm font-medium cursor-pointer shadow-sm transition">
          {uploading ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileUp className="w-4 h-4" />}
          {uploading ? "Uploading…" : "Choose PDF Report"}
          <input type="file" accept="application/pdf,.pdf" className="hidden" onChange={handleFileChange} disabled={uploading} />
        </label>
      </div>

      {uploadNotice && (
        <div className="rounded-xl bg-brand-50 border border-brand-200 px-4 py-2.5 text-sm text-brand-900">
          {uploadNotice}
        </div>
      )}
      {error && (
        <div className="rounded-xl bg-rose-50 border border-rose-200 px-4 py-2.5 text-sm text-rose-800">
          {error}
        </div>
      )}

      {/* Recent reports selector */}
      {reportsQ.data && reportsQ.data.length > 0 && (
        <div className="flex items-center gap-2 overflow-x-auto pb-1">
          <span className="text-xs font-medium text-slate-500 shrink-0">Reports:</span>
          {reportsQ.data.map((r) => (
            <button
              key={r.id}
              type="button"
              onClick={() => setActiveId(r.id)}
              className={`shrink-0 px-3 py-1.5 rounded-lg text-xs font-medium border transition ${
                r.id === activeId
                  ? "bg-brand-700 text-white border-brand-700"
                  : "bg-white text-slate-700 border-slate-200 hover:border-brand-400"
              }`}
            >
              {r.filename} <span className="opacity-75">({r.status})</span>
            </button>
          ))}
        </div>
      )}

      {/* RFC Figure 1: Side-by-Side Review Queue */}
      {rep && (rep.status === "queued" || rep.status === "processing") && (
        <div className="bg-white border border-slate-200 rounded-2xl p-12 text-center">
          <Loader2 className="w-8 h-8 text-brand-700 animate-spin mx-auto mb-3" />
          <p className="text-sm font-medium text-slate-800">Parsing {rep.filename}…</p>
          <p className="text-xs text-slate-500 mt-1">
            Running encrypted storage &amp; Indian lab alias extraction in the background worker.
          </p>
        </div>
      )}

      {rep && rep.status === "failed" && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800">
          <p className="font-semibold">Failed to parse {rep.filename}</p>
          <p className="mt-1 text-xs">{rep.error}</p>
        </div>
      )}

      {rep && (rep.status === "needs_review" || rep.status === "completed") && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
          {/* Left: Original PDF Preview */}
          <div className="xl:col-span-5 bg-white border border-slate-200 rounded-2xl shadow-sm overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-200 bg-slate-50 flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-700 truncate">
                Original PDF: {rep.filename}
              </span>
              <span className="text-[11px] text-slate-500">{rep.page_count ?? "?"} pages</span>
            </div>
            <iframe
              title="Original PDF preview"
              src={api.reportFileUrl(rep.id)}
              className="w-full h-[640px] bg-slate-100"
            />
          </div>

          {/* Right: Review Queue Table */}
          <div className="xl:col-span-7 bg-white border border-slate-200 rounded-2xl shadow-sm p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">
                  Review Extracted Biomarkers{" "}
                  {flaggedCount > 0 && (
                    <span className="ml-1 text-xs font-medium text-amber-800 bg-amber-100 px-2 py-0.5 rounded-full">
                      {flaggedCount} Flagged
                    </span>
                  )}
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Low-confidence rows or missing units are highlighted in amber. Nothing enters your Youth Score until confirmed.
                </p>
              </div>
              <button
                type="button"
                onClick={addMissedRow}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <Plus className="w-3.5 h-3.5" />
                Add row
              </button>
            </div>

            {rep.warnings.length > 0 && (
              <div className="mb-3 space-y-1.5">
                {rep.warnings.map((w, i) => (
                  <div key={i} className="flex items-start gap-2 rounded-xl bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-900">
                    <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-amber-600" />
                    <span>{w}</span>
                  </div>
                ))}
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mb-4">
              <div>
                <label className="block text-[11px] font-medium text-slate-600 mb-1">Detected Lab</label>
                <input
                  value={labName}
                  onChange={(e) => setLabName(e.target.value)}
                  placeholder="e.g. Thyrocare"
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-slate-600 mb-1">Collection Date</label>
                <input
                  type="date"
                  value={collectedDate}
                  onChange={(e) => setCollectedDate(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                />
              </div>
            </div>

            <div className="overflow-x-auto border border-slate-200 rounded-xl">
              <table className="w-full text-xs">
                <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                  <tr>
                    <th className="text-left px-3 py-2 font-medium">Biomarker</th>
                    <th className="text-left px-2 py-2 font-medium w-24">Value</th>
                    <th className="text-left px-2 py-2 font-medium w-28">Unit</th>
                    <th className="text-left px-2 py-2 font-medium w-24">Status</th>
                    <th className="px-2 py-2 w-10" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {rows.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                        No rows extracted. Click &ldquo;Add row&rdquo; to enter values from the PDF on the left.
                      </td>
                    </tr>
                  ) : (
                    rows.map((row) => {
                      const bm = bmMap.get(row.metric_id);
                      const units = bm?.units ?? (row.unit ? [row.unit] : []);
                      const isRejected = row.action === "reject";
                      return (
                        <tr
                          key={row.localId}
                          className={
                            isRejected
                              ? "bg-slate-50 opacity-50"
                              : row.needs_review
                              ? "bg-amber-50/70"
                              : "bg-white"
                          }
                        >
                          <td className="px-3 py-2">
                            <select
                              disabled={isRejected}
                              value={row.metric_id}
                              onChange={(e) => {
                                const next = bmMap.get(e.target.value);
                                updateRow(row.localId, {
                                  metric_id: e.target.value,
                                  unit: next && !next.units.includes(row.unit) ? next.unit : row.unit,
                                });
                              }}
                              className="w-full rounded-md border border-slate-300 bg-white px-2 py-1 text-xs"
                            >
                              <option value="">Select…</option>
                              {catalogQ.data?.biomarkers.map((b) => (
                                <option key={b.id} value={b.id}>
                                  {b.name}
                                </option>
                              ))}
                            </select>
                            {row.flags.length > 0 && (
                              <p className="text-[10px] text-amber-700 mt-0.5">{row.flags.join(", ")}</p>
                            )}
                          </td>
                          <td className="px-2 py-2">
                            <input
                              disabled={isRejected}
                              value={row.value}
                              onChange={(e) => updateRow(row.localId, { value: e.target.value })}
                              className="w-full rounded-md border border-slate-300 px-2 py-1 text-xs tabular-nums"
                            />
                          </td>
                          <td className="px-2 py-2">
                            <select
                              disabled={isRejected}
                              value={row.unit}
                              onChange={(e) => updateRow(row.localId, { unit: e.target.value })}
                              className={`w-full rounded-md border bg-white px-2 py-1 text-xs ${
                                !row.unit && !isRejected ? "border-amber-400 text-amber-800" : "border-slate-300"
                              }`}
                            >
                              <option value="">Unit…</option>
                              {!units.includes(row.unit) && row.unit && <option value={row.unit}>{row.unit}</option>}
                              {units.map((u) => (
                                <option key={u} value={u}>
                                  {u}
                                </option>
                              ))}
                            </select>
                          </td>
                          <td className="px-2 py-2">
                            {isRejected ? (
                              <span className="text-slate-500">Skipped</span>
                            ) : row.needs_review ? (
                              <span className="inline-flex items-center gap-1 text-amber-800 font-medium">
                                Review
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1 text-emerald-700 font-medium">
                                <CheckCircle2 className="w-3.5 h-3.5" />
                                Verified
                              </span>
                            )}
                          </td>
                          <td className="px-2 py-2 text-right">
                            <button
                              type="button"
                              onClick={() => updateRow(row.localId, { action: isRejected ? "approve" : "reject" })}
                              className="text-slate-400 hover:text-rose-600"
                              title={isRejected ? "Include row" : "Skip row"}
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>

            <div className="mt-4 flex items-center justify-between gap-3">
              <p className="text-[11px] text-yc-muted">
                Approved rows are saved to your health history and used to compute your Youth Score.
              </p>
              <button
                type="button"
                disabled={confirmBusy || rows.filter((r) => r.action === "approve").length === 0}
                onClick={handleConfirm}
                className="px-5 py-2.5 rounded-xl bg-brand-700 hover:bg-brand-800 disabled:opacity-50 text-white text-sm font-medium shadow-sm transition shrink-0"
              >
                {confirmBusy ? "Confirming…" : "Confirm & Generate Score"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
