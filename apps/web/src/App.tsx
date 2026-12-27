import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import type { User } from "@youthcraft/core";
import { api, getStoredToken, setStoredToken } from "./lib/api";
import { AuthView } from "./components/AuthView";
import { DashboardView } from "./components/DashboardView";
import { UploadReviewView } from "./components/UploadReviewView";
import { ManualEntryView } from "./components/ManualEntryView";
import { AccountView } from "./components/AccountView";
import { QuickScreenView } from "./components/QuickScreenView";
import { MissionsView } from "./components/MissionsView";
import { DoneDustedView } from "./components/DoneDustedView";

type Tab = "dashboard" | "quick-screen" | "missions" | "done" | "upload" | "manual" | "account";

export default function App() {
  const qc = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(true);
  const [tab, setTab] = useState<Tab>("dashboard");
  const [selectedReportId, setSelectedReportId] = useState<string | null>(null);

  useEffect(() => {
    const tok = getStoredToken();
    if (!tok) {
      setChecking(false);
      return;
    }
    api
      .me()
      .then((u) => setUser(u))
      .catch(() => setStoredToken(null))
      .finally(() => setChecking(false));
  }, []);

  async function handleLogout() {
    try {
      await api.logout();
    } catch {
      // ignore
    }
    setStoredToken(null);
    qc.clear();
    setUser(null);
    setTab("dashboard");
  }

  function navigate(next: Tab, reportId?: string) {
    if (reportId) setSelectedReportId(reportId);
    setTab(next);
  }

  if (checking) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-sm text-slate-500">
        Loading YouthCraft…
      </div>
    );
  }

  if (!user) {
    return (
      <AuthView
        onAuthed={(u) => {
          qc.clear();
          setUser(u);
          setTab("dashboard");
        }}
      />
    );
  }

  const initials = (user.display_name || user.email)
    .split(/\s+/)
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="min-h-screen bg-yc-cream text-yc-ink">
      <header className="sticky top-0 z-30 bg-white/90 backdrop-blur border-b border-yc-line">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-14 flex items-center justify-between gap-4">
          <div className="flex items-center gap-6">
            <button
              type="button"
              onClick={() => navigate("dashboard")}
              className="flex items-center gap-2 font-bold text-slate-900 tracking-tight"
            >
              <span className="w-7 h-7 rounded-lg bg-brand-700 text-white flex items-center justify-center text-sm">
                Y
              </span>
              YouthCraft
            </button>
            <nav className="flex items-center gap-1 overflow-x-auto">
              {(
                [
                  ["dashboard", "Scorecard"],
                  ["quick-screen", "Quick Screen"],
                  ["missions", "Missions"],
                  ["done", "Done & Dusted"],
                  ["upload", "Upload Report"],
                  ["manual", "Manual Entry"],
                ] as [Tab, string][]
              ).map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => navigate(id)}
                  className={`shrink-0 px-3 py-1.5 rounded-full text-xs sm:text-sm font-medium transition ${
                    tab === id
                      ? "bg-yc-mint text-brand-800"
                      : "text-yc-muted hover:text-yc-ink hover:bg-slate-100"
                  }`}
                >
                  {label}
                </button>
              ))}
            </nav>
          </div>
          <button
            type="button"
            onClick={() => navigate("account")}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition ${
              tab === "account"
                ? "bg-brand-50 border-brand-200 text-brand-800"
                : "bg-white border-slate-200 text-slate-700 hover:bg-slate-50"
            }`}
          >
            Account [{initials}]
          </button>
        </div>
      </header>

      <main>
        {tab === "dashboard" && <DashboardView onNavigate={navigate} />}
        {tab === "quick-screen" && <QuickScreenView onOpenMissions={() => navigate("missions")} />}
        {tab === "missions" && <MissionsView />}
        {tab === "done" && <DoneDustedView />}
        {tab === "upload" && (
          <UploadReviewView
            initialReportId={selectedReportId}
            onScoreReady={() => setTab("dashboard")}
          />
        )}
        {tab === "manual" && <ManualEntryView onSaved={() => setTab("dashboard")} />}
        {tab === "account" && (
          <AccountView
            user={user}
            onUserUpdated={(u) => {
              setUser(u);
              qc.invalidateQueries({ queryKey: ["score-current"] });
              qc.invalidateQueries({ queryKey: ["catalog"] });
            }}
            onLogout={handleLogout}
          />
        )}
      </main>
    </div>
  );
}
