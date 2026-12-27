# YouthCraft Android Companion Sync App — Implementation Plan

**Goal:** Build a focused, lightweight **Android app** whose sole purpose is:
1. Sign in to YouthCraft (email/password or Google Sign-In) with explicit wearable-sync consent.
2. Read relevant health & fitness metrics from **Android Health Connect** (populated by the phone and paired smartwatches such as Wear OS, Samsung Galaxy Watch, Pixel Watch, Fitbit, Garmin/Amazfit/OnePlus bridges).
3. Normalize and upload incremental, deduplicated observations to the YouthCraft FastAPI backend (`POST /api/v1/wearables/sync`) so the web Scorecard, Missions, and Youth Score stay automatically up to date.

> **Why Health Connect?** Android Health Connect is built into Android 14+ (and installable via Play Store on Android 9–13). Reading from one unified on-device API supports nearly every Android smartwatch brand without maintaining separate vendor OAuth integrations in v1.

---

## 1. What Data Is Relevant to YouthCraft (Priority Mapping)

Mapped directly against the existing Phase 0 **Quick Screen** (`quick_screen.json`), **Missions** (`missions.json`), and future **Youth Score** domains:

### Tier 1 — High-Impact v1 Sync (Maps Directly to Existing Questions & Missions)

| Health Connect Record Type | Unit | YouthCraft Mapping | Value to Product |
| --- | --- | --- | --- |
| `StepsRecord` | `count` | `AT-Q011-02` (Daily steps) | Auto-fills daily movement missions & activity score |
| `ExerciseSessionRecord` | `min` + type | `Q101` (Moderate/vigorous min/wk), `AT-Q002-01` (Aerobic min), `AT-Q011-03` (Strength sessions), `AT-Q030-02` (30+ min exercise days) | Auto-completes weekly aerobic, interval & strength check-ins |
| `ActiveCaloriesBurnedRecord` | `kcal` | Activity domain / daily energy | Contextualizes exercise intensity & volume |
| `DistanceRecord` | `m` | Walking / aerobic volume (`AT-Q011-01/05`) | Supports 1 km steady-walk & cardio tracking |
| `SleepSessionRecord` (+ stages) | `min`, timestamps | `Q035` (*already tagged "Tier 3: Device Auto-Capture"*), `AT-Q035-01` (fixed bedtime schedule), `AT-Q035-02` (sleep hours), `AT-Q035-03` (bedtime) | Auto-computes sleep duration, consistency & sleep-stage breakdown |
| `HeartRateRecord` & `RestingHeartRateRecord` | `bpm` | Cardiovascular domain | Resting HR trend — strong longitudinal mortality/fitness marker |
| `HeartRateVariabilityRmssdRecord` | `ms` | Recovery / stress domain | Autonomic recovery & biological-age signal |
| `WeightRecord` & `HeightRecord` | `kg`, `cm` | `Q040` (BMI) | Keeps BMI up to date without manual typing |

### Tier 2 — Useful Clinical & Longevity Metrics (Sync If Available on Watch)

| Health Connect Record Type | Unit | YouthCraft Relevance |
| --- | --- | --- |
| `Vo2MaxRecord` | `mL/kg/min` | Direct proxy for `Q002` (cardiorespiratory fitness / stair breathlessness) |
| `BloodPressureRecord` | `mmHg` | Matches `Q001` (systolic BP — high Life-days impact!) |
| `OxygenSaturationRecord` (SpO2) | `%` | Overnight / respiratory recovery & red-flag awareness |
| `RespiratoryRateRecord` | `breaths/min` | Sleep/illness trend signal |
| `BodyFatRecord` / `LeanBodyMassRecord` | `%` / `kg` | Stronger metabolic signal than BMI alone |
| `BloodGlucoseRecord` | `mg/dL` | Future CGM integration alongside lab `HbA1c` / fasting glucose |

### Explicitly Out of Scope (Not Available / Not Reliable via Health Connect)
- Vendor-proprietary composite scores (Garmin Body Battery, Whoop Recovery, Fitbit Readiness, Oura Readiness) — not exposed by Health Connect.
- Raw PPG/ECG waveform files — large binary blobs with little v1 value.
- Medical diagnosis — all synced data stays strictly informational; critical thresholds only raise safety notices.

---

## 2. Architecture (Reusing Our Monorepo & Existing Backend)

```mermaid
flowchart LR
  Watch["Smartwatch / Phone Sensors"] --> HC["Android Health Connect"]
  HC --> App["apps/mobile (React Native + Expo)"]
  Core["packages/core (@youthcraft/core)"] --> App
  App -->|"HTTPS + JWT (anchored sync)"| API["FastAPI Backend (Render)"]
  API --> DB["Neon Postgres (observations + sync cursors)"]
  DB --> Web["apps/web (Vercel Scorecard & Missions)"]
```

- **App Location:** `apps/mobile/` inside the existing npm workspaces monorepo.
- **Framework:** **React Native (Expo Development Build)** using `react-native-health-connect`. *(Requires an Expo dev build / EAS Build rather than Expo Go because Health Connect needs native Android manifest permissions.)*
- **Shared Logic:** Directly reuses `@youthcraft/core` (`packages/core/src/`) for API client, TypeScript types, and auth flows.
- **Auth Token Storage:** `expo-secure-store` (Android Keystore-backed encrypted storage) — never plain `AsyncStorage`.
- **Minimal UI (4 screens only):**
  1. **Sign In** — Email/password (same `/api/v1/auth/login`), with explicit **Health Data Sync Consent** (`POST /api/v1/auth/consents`).
  2. **Permissions** — Guided checklist requesting *read-only* Health Connect permissions per metric group, showing which sensors are available on the user's device.
  3. **Sync Status (Home)** — Last sync timestamp, per-metric counts uploaded, big **Sync Now** button, toggle for automatic background sync, and clear error/re-auth states.
  4. **Settings** — Toggle individual metric groups (Sleep, Activity, Heart, Body), revoke consent & clear local sync cursor, Sign Out.

---

## 3. Backend Contract Additions (`backend/`)

Add cleanly alongside existing endpoints (no breaking changes to M1):

1. **Database Tables (`backend/app/models.py`):**
   - `WearableConnection` (`id`, `user_id`, `provider="health_connect"`, `device_label`, `status`, `last_synced_at`, `created_at`)
   - `WearableSyncCursor` (`connection_id`, `record_type`, `change_token`, `updated_at`) — stores Health Connect `ChangesToken` for fast incremental deltas.
2. **Endpoints (`backend/app/routers/wearables.py`):**
   - `POST /api/v1/connections/health_connect/authorize` — registers the phone connection after explicit consent.
   - `POST /api/v1/wearables/sync` — accepts a batch of normalized canonical records (plus updated `change_token` per record type) and writes immutable `observations` rows with:
     - `source_type="wearable"`
     - `source_name` (origin package, e.g. `com.sec.android.app.shealth`, `com.google.android.apps.fitness`, `com.garmin.android.apps.connectmobile`)
     - `effective_start_datetime` & `effective_end_datetime` (ISO 8601 + offset)
     - `timezone` (IANA)
     - **Deduplication key (RFC §5.4):** `(user_id, source_name, metric_id, effective_start_datetime, effective_end_datetime)`
     - **Double-counting prevention:** raw samples (e.g., 5-min HR samples) and daily aggregates (e.g., daily resting HR, daily step total) are stored with distinct `metric_id`s.
   - `GET /api/v1/connections` & `DELETE /api/v1/connections/{id}` — view sync status & revoke access from either mobile or web.
3. **Catalog Extension (`backend/app/catalog/biomarkers.json` or `wearable_metrics.json`):**
   - Register Tier 1 wearable `metric_id`s (`steps_daily`, `sleep_duration_min`, `sleep_bedtime_offset_min`, `resting_hr_bpm`, `hrv_rmssd_ms`, `active_minutes_daily`, `exercise_sessions_weekly`, `weight_kg`, `bmi`, `vo2max`, `bp_systolic_mmhg`, `bp_diastolic_mmhg`).
4. **Source Precedence (when phone + watch both write the same metric):**
   - Retain all raw observations from every source, and prefer dedicated smartwatch apps over phone-only pedometers during scoring/auto-check-ins (e.g. `Wear OS / Samsung Health / Garmin > Google Fit / Android step sensor`).
5. **Auto-Check-In Bridge (Optional Phase 2):**
   - Feed synced daily totals into `MissionCheckin` automatically for device-trackable missions (`AT-Q011-02` steps, `AT-Q035-02` sleep hours, `AT-Q002-01` aerobic minutes) so the web **Missions** tab feels alive with zero manual tapping.

---

## 4. Background Sync Strategy (Android Constraints)

- **Initial Backfill:** Pull the last **30 days** on first connect using `readRecords` in chunked batches (max 250 records/request).
- **Incremental Sync:** Use Health Connect **`getChangesToken` / `getChanges`** API so subsequent syncs fetch only new/edited/deleted records (including tombstones → mark observation `status="entered_in_error"` via immutable revision).
- **Background Scheduling:** `WorkManager` via `expo-background-fetch` / `expo-task-manager` every **6–12 hours** when on network & not battery-restricted, with exponential backoff on failure. Note: Android 15+ requires the `READ_HEALTH_DATA_IN_BACKGROUND` permission with a clear user prompt.
- **No Raw Health Data Cached on Disk:** Keep only the opaque `change_token`, last-sync timestamp, and summary counts on the phone.

---

## 5. Phased Implementation Roadmap

1. **Phase A — Backend Sync Contract & Deduplication (2–3 days)**
   - Add `WearableConnection` / `WearableSyncCursor` models, `POST /api/v1/wearables/sync`, dedup tests, and wearable `metric_id` definitions.
2. **Phase B — Expo App Scaffold & Auth (2 days)**
   - Initialize `apps/mobile/` inside the monorepo, wire `@youthcraft/core`, `expo-secure-store`, Login + Consent screen, and EAS dev build profile.
3. **Phase C — Health Connect Integration (3–4 days)**
   - Integrate `react-native-health-connect`, permission onboarding for Tier 1 records, 30-day backfill, and `getChangesToken` incremental sync.
4. **Phase D — Background Sync, Source Precedence & QA (2–3 days)**
   - Wire WorkManager periodic sync, test multi-source deduplication (phone + smartwatch writing overlapping steps/sleep), verify timezone handling across midnight boundaries, and add a **Connected Devices** section on the web `Account` tab.

---

## Confirmed Decisions (Locked In)
1. **Tech stack:** **React Native (Expo Dev Build)** inside `apps/mobile/` (reuses `@youthcraft/core`). Fall back to native **Kotlin / Jetpack Compose** only if a Health Connect requirement cannot be met cleanly via Expo.
2. **Metric scope:** Include **all possible Tier 1 + Tier 2 Health Connect metrics**, gracefully detecting and skipping record types unavailable on the user's specific phone or watch.
3. **Mission auto-fill & Scorecard:** **Support both** — feed synced data into Scorecard observations *and* matching Mission check-ins — paired with a **Settings & Synced Data** screen (on mobile and web) where users can:
   - Enable/disable individual metric groups and auto-fill per source.
   - **View** all synced watch/phone observations (showing origin app, timestamp, and unit).
   - **Edit** synced values via immutable corrections (`POST /api/v1/observations/{id}/correction`), preserving raw source records.
4. **Distribution:** **APK first** (local Gradle / EAS internal APK for direct sideloading before Play Store submission).
