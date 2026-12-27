export interface User {
  id: string;
  email: string;
  display_name: string;
  role: string;
  is_seed_persona: boolean;
  date_of_birth: string | null;
  sex: "male" | "female" | "other" | null;
  timezone: string;
  consents: Record<string, boolean>;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface AuthConfig {
  google_enabled: boolean;
  google_client_id: string | null;
  llm_available: boolean;
  consent_version: string;
  demo_personas: { key: string; name: string; email: string }[];
}

export interface CatalogDomain {
  id: string;
  name: string;
}

export interface CatalogBiomarker {
  id: string;
  name: string;
  domain: string;
  unit: string;
  units: string[];
  optimal: { lo: string | null; hi: string | null };
  reference: { lo: string | null; hi: string | null };
  critical: { lo: string | null; hi: string | null };
  diagnostic_only: boolean;
  validity_days: number;
}

export interface CatalogResponse {
  version: string;
  domains: CatalogDomain[];
  biomarkers: CatalogBiomarker[];
}

export interface ExtractedRow {
  id: string;
  row_index: number;
  page: number | null;
  line_text: string;
  raw_name: string;
  raw_value: string;
  raw_unit: string;
  raw_reference_range: string;
  metric_id: string | null;
  value: string | null;
  unit: string | null;
  confidence: number;
  flags: string[];
  needs_review: boolean;
  source: string;
}

export interface LabReport {
  id: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  sha256: string;
  status: "queued" | "processing" | "needs_review" | "completed" | "failed";
  lab_name: string | null;
  collected_at: string | null;
  page_count: number | null;
  extraction_method: string | null;
  warnings: string[];
  error: string | null;
  created_at: string;
  confirmed_at: string | null;
  rows: ExtractedRow[];
}

export interface UploadReportResponse {
  job_id: string;
  report_id: string;
  status: string;
  duplicate: boolean;
  sha256: string;
}

export interface ConfirmRowInput {
  row_id: string | null;
  action: "approve" | "reject";
  metric_id: string | null;
  value: string | null;
  unit: string | null;
}

export interface Observation {
  id: string;
  user_id: string;
  metric_id: string;
  source_type: string;
  source_name: string | null;
  value: string;
  unit_source: string;
  value_normalized: string | null;
  unit_normalized: string | null;
  effective_start_datetime: string;
  timezone: string;
  status: string;
  quality_flags: string[];
  review_status: "pending" | "approved" | "rejected";
  raw_payload_reference: string;
  report_id: string | null;
  revision: number;
  supersedes_id: string | null;
  correction_reason: string | null;
  created_at: string;
}

export interface DomainScore {
  domain: string;
  domain_name: string;
  score: number;
  count: number;
}

export interface BiomarkerScore {
  observation_id: string;
  metric_id: string;
  name: string;
  domain: string;
  domain_name: string;
  normalized_value: number;
  value: string;
  unit: string;
  status: "optimal" | "suboptimal" | "out_of_range" | "critical";
  status_label: string;
  direction: string;
  points: number;
  weight: number;
  optimal_range: string;
  reference_range: string;
  insight: string;
  source_type: string | null;
  source_name: string | null;
  report_id: string | null;
  effective_start_datetime: string | null;
  raw_value: string | null;
  raw_unit: string | null;
  raw_payload_reference: string | null;
}

export interface SafetyFlag {
  observation_id: string;
  metric_id: string;
  name: string;
  normalized_value: number;
  value: string;
  unit: string;
  side: "low" | "high";
  review_status: string | null;
  message: string;
}

export interface ScoreResponse {
  score_run_id: string;
  engine: "lean4" | "python-reference";
  engine_version: string;
  catalog_version: string;
  as_of: string;
  youth_score: number | null;
  domains: DomainScore[];
  biomarkers: BiomarkerScore[];
  contributing_observation_ids: string[];
  excluded: { observation_id: string; reason: string }[];
  safety_flags: SafetyFlag[];
  verified_lab_count: number;
  total_observation_count: number;
}

export interface JourneyScorecard {
  answered_questions: number;
  total_questions: number;
  committed_questions: number;
  potential_loss_days: number;
  reclaimable_days: number;
  reclaimable_years?: number;
  committed_reclaimable_days?: number;
  still_to_claim_days: number;
  claimed_days: number;
  cap_days?: number;
  progress_pct?: number;
  life_years_gained: number;
  last_claimed_date?: string | null;
  scorecard_message?: string;
  active_missions: number;
  done_count: number;
  skipped_count: number;
  total_checkins?: number;
  positive_checkins?: number;
  qs_answered_ids: string[];
}

export interface QuickScreenQuestion {
  id: string;
  c: string;
  s: string;
  k: string;
  q: string;
  d: string;
  m: string;
  o: string[];
  l: number[];
  r: number[];
  a: string;
  t: string;
  u: string;
}

export interface QuickScreenResponse {
  categories: string[];
  questions: QuickScreenQuestion[];
  answers: Record<string, { option_index: number | null; committed: boolean }>;
  scorecard: JourneyScorecard;
}

export interface MissionItem {
  id: string;
  question_id: string;
  question_text: string;
  category: string;
  subcategory: string;
  action: string;
  prompt: string;
  period: "D" | "W" | "M" | "Q" | "E";
  input_type: string;
  options: string[] | null;
  unit: string | null;
  weight_pct: number;
  claim_days: number;
  in_my_missions: boolean;
  period_key: string;
  current_value: number | string | null;
  current_rating: "Excellent" | "Good" | "Needs action" | "Logged" | null;
  feedback: string | null;
  progress_pos: number;
  progress_req: number;
  ready_to_claim: boolean;
  state: "active" | "claimed" | "skipped";
  claimed_days: number;
}

export interface MissionsResponse {
  categories: string[];
  periods: { k: string; n: string }[];
  has_committed: boolean;
  items: MissionItem[];
  scorecard: JourneyScorecard;
}

export interface WearableMetricGroup {
  id: string;
  name: string;
  default_enabled: boolean;
}

export interface WearableMetricSpec {
  id: string;
  name: string;
  group: string;
  unit: string;
  hc_record: string;
  mission_action: string | null;
  tier: number;
}

export interface WearableCatalog {
  version: string;
  groups: WearableMetricGroup[];
  metrics: WearableMetricSpec[];
}

export interface WearableConnectionSettings {
  enabled_groups: Record<string, boolean>;
  auto_fill_missions: boolean;
}

export interface WearableConnection {
  id: string;
  provider: string;
  device_label: string;
  status: "active" | "revoked";
  settings: WearableConnectionSettings;
  last_synced_at: string | null;
  last_record_count: number;
  cursors: Record<string, string>;
}

export interface WearableRecordInput {
  metric_id: string;
  value: string;
  unit: string;
  source_name: string;
  effective_start_datetime: string;
  effective_end_datetime?: string | null;
  timezone?: string;
  raw_ref?: string;
  deleted?: boolean;
}

export interface WearableSyncResult {
  ok: boolean;
  inserted: number;
  deduped: number;
  skipped_disabled: number;
  mission_updates: number;
  last_synced_at: string;
}
