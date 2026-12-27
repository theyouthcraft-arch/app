import type {
  AuthConfig,
  AuthResponse,
  CatalogResponse,
  ConfirmRowInput,
  JourneyScorecard,
  LabReport,
  MissionsResponse,
  Observation,
  QuickScreenResponse,
  ScoreResponse,
  UploadReportResponse,
  User,
  WearableCatalog,
  WearableConnection,
  WearableConnectionSettings,
  WearableRecordInput,
  WearableSyncResult,
} from "./types";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export interface ClientOptions {
  baseUrl?: string;
  getToken: () => string | null;
}

export function createYouthCraftClient(opts: ClientOptions) {
  const base = opts.baseUrl ?? "";

  async function req<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers);
    const token = opts.getToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    const res = await fetch(`${base}${path}`, {
      ...init,
      headers,
      credentials: "include",
    });
    if (!res.ok) {
      let msg = `${res.status} ${res.statusText}`;
      try {
        const body = await res.json();
        if (body?.detail) msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      } catch {
        // ignore JSON parse error
      }
      throw new ApiError(res.status, msg);
    }
    if (res.status === 204) return undefined as T;
    return res.json() as Promise<T>;
  }

  return {
    health: () => req<{ ok: boolean; lean_core_available: boolean }>("/healthz"),
    authConfig: () => req<AuthConfig>("/api/v1/auth/config"),
    signup: (body: {
      email: string;
      password: string;
      display_name: string;
      consent_health_data: boolean;
      consent_llm_fallback?: boolean;
      sex?: "male" | "female" | "other";
      date_of_birth?: string;
      timezone?: string;
    }) => req<AuthResponse>("/api/v1/auth/signup", { method: "POST", body: JSON.stringify(body) }),
    login: (email: string, password: string) =>
      req<AuthResponse>("/api/v1/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
    demoLogin: (persona: string) =>
      req<AuthResponse>("/api/v1/auth/demo", { method: "POST", body: JSON.stringify({ persona }) }),
    logout: () => req<{ ok: boolean }>("/api/v1/auth/logout", { method: "POST" }),
    me: () => req<User>("/api/v1/auth/me"),
    updateProfile: (body: Partial<Pick<User, "display_name" | "date_of_birth" | "sex" | "timezone">>) =>
      req<User>("/api/v1/auth/profile", { method: "PATCH", body: JSON.stringify(body) }),
    updateConsent: (consent_type: "health_data_processing" | "llm_pdf_fallback", granted: boolean) =>
      req<User>("/api/v1/auth/consents", { method: "POST", body: JSON.stringify({ consent_type, granted }) }),
    catalog: () => req<CatalogResponse>("/api/v1/catalog"),
    listReports: () => req<LabReport[]>("/api/v1/lab-reports"),
    getReport: (jobId: string) => req<LabReport>(`/api/v1/lab-reports/${jobId}`),
    reportFileUrl: (jobId: string) => `${base}/api/v1/lab-reports/${jobId}/file`,
    uploadReport: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return req<UploadReportResponse>("/api/v1/lab-reports", { method: "POST", body: form });
    },
    confirmReport: (jobId: string, body: { collected_at?: string; lab_name?: string; rows: ConfirmRowInput[] }) =>
      req<{ report_id: string; status: string; approved_count: number; rejected_count: number }>(
        `/api/v1/lab-reports/${jobId}/confirm`,
        { method: "POST", body: JSON.stringify(body) }
      ),
    listObservations: () => req<Observation[]>("/api/v1/observations"),
    createObservation: (body: {
      metric_id: string;
      value: string;
      unit_source: string;
      effective_start_datetime?: string;
      timezone?: string;
      source_name?: string;
      review_status?: "approved" | "pending";
    }) => req<Observation>("/api/v1/observations", { method: "POST", body: JSON.stringify(body) }),
    correctObservation: (
      obsId: string,
      body: {
        value?: string;
        unit_source?: string;
        review_status?: "approved" | "pending" | "rejected";
        status?: "final" | "entered_in_error";
        reason: string;
      }
    ) => req<Observation>(`/api/v1/observations/${obsId}/correction`, { method: "POST", body: JSON.stringify(body) }),
    currentScore: () => req<ScoreResponse>("/api/v1/score/current"),
    quickScreen: () => req<QuickScreenResponse>("/api/v1/journey/quick-screen"),
    answerQuickScreen: (body: { question_id: string; option_index?: number; committed?: boolean }) =>
      req<{ ok: boolean; scorecard: JourneyScorecard }>("/api/v1/journey/quick-screen/answer", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    missions: () => req<MissionsResponse>("/api/v1/journey/missions"),
    checkinMission: (action_id: string, value: number | string) =>
      req<{ ok: boolean; period_key: string; rating: string; scorecard: JourneyScorecard }>(
        "/api/v1/journey/missions/checkin",
        { method: "POST", body: JSON.stringify({ action_id, value }) }
      ),
    setMissionState: (action_id: string, state: "active" | "claimed" | "skipped") =>
      req<{ ok: boolean; state: string; scorecard: JourneyScorecard }>(
        `/api/v1/journey/missions/${action_id}/state`,
        { method: "POST", body: JSON.stringify({ state }) }
      ),
    journeyScorecard: () => req<JourneyScorecard>("/api/v1/journey/scorecard"),
    wearableCatalog: () => req<WearableCatalog>("/api/v1/wearables/catalog"),
    listConnections: () => req<WearableConnection[]>("/api/v1/connections"),
    authorizeHealthConnect: (device_label: string) =>
      req<WearableConnection>("/api/v1/connections/health_connect/authorize", {
        method: "POST",
        body: JSON.stringify({ device_label }),
      }),
    updateConnectionSettings: (connectionId: string, body: Partial<WearableConnectionSettings>) =>
      req<WearableConnection>(`/api/v1/connections/${connectionId}/settings`, {
        method: "PATCH",
        body: JSON.stringify(body),
      }),
    revokeConnection: (connectionId: string) =>
      req<{ ok: boolean; id: string; status: string }>(`/api/v1/connections/${connectionId}`, {
        method: "DELETE",
      }),
    syncWearables: (body: { connection_id: string; records: WearableRecordInput[]; cursors?: Record<string, string> }) =>
      req<WearableSyncResult>("/api/v1/wearables/sync", { method: "POST", body: JSON.stringify(body) }),
    listWearableObservations: (metric_id?: string) =>
      req<Observation[]>(`/api/v1/wearables/observations${metric_id ? `?metric_id=${encodeURIComponent(metric_id)}` : ""}`),
  };
}
