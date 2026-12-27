import {
  getGrantedPermissions,
  getSdkStatus,
  initialize,
  readRecords,
  requestPermission,
  SdkAvailabilityStatus,
  type Permission,
} from "react-native-health-connect";
import type { WearableRecordInput } from "@youthcraft/core";

/**
 * Tier 1 + Tier 2 Health Connect record types.
 * Unavailable types on a given phone/watch are gracefully skipped during sync.
 */
export const SYNC_PERMISSIONS: Permission[] = [
  { accessType: "read", recordType: "Steps" },
  { accessType: "read", recordType: "ActiveCaloriesBurned" },
  { accessType: "read", recordType: "Distance" },
  { accessType: "read", recordType: "ExerciseSession" },
  { accessType: "read", recordType: "SleepSession" },
  { accessType: "read", recordType: "HeartRate" },
  { accessType: "read", recordType: "RestingHeartRate" },
  { accessType: "read", recordType: "HeartRateVariabilityRmssd" },
  { accessType: "read", recordType: "Weight" },
  { accessType: "read", recordType: "Height" },
  { accessType: "read", recordType: "BodyFat" },
  { accessType: "read", recordType: "LeanBodyMass" },
  { accessType: "read", recordType: "Vo2Max" },
  { accessType: "read", recordType: "BloodPressure" },
  { accessType: "read", recordType: "OxygenSaturation" },
  { accessType: "read", recordType: "RespiratoryRate" },
  { accessType: "read", recordType: "BloodGlucose" },
];

export async function ensureHealthConnectReady(): Promise<{ ok: boolean; reason?: string }> {
  const status = await getSdkStatus();
  if (status === SdkAvailabilityStatus.SDK_UNAVAILABLE) {
    return { ok: false, reason: "Health Connect is not available on this device." };
  }
  if (status === SdkAvailabilityStatus.SDK_UNAVAILABLE_PROVIDER_UPDATE_REQUIRED) {
    return { ok: false, reason: "Please install or update Health Connect from the Play Store." };
  }
  const initialized = await initialize();
  if (!initialized) {
    return { ok: false, reason: "Could not initialize Health Connect." };
  }
  return { ok: true };
}

export async function requestAllReadPermissions(): Promise<number> {
  const granted = await requestPermission(SYNC_PERMISSIONS);
  return granted.length;
}

export async function countGrantedPermissions(): Promise<number> {
  const granted = await getGrantedPermissions();
  return granted.length;
}

function tzName(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "Asia/Kolkata";
  } catch {
    return "Asia/Kolkata";
  }
}

function originOf(rec: any): string {
  return rec?.metadata?.dataOrigin || "android.health_connect";
}

function minutesBetween(startIso: string, endIso: string): number {
  return Math.max(0, Math.round((new Date(endIso).getTime() - new Date(startIso).getTime()) / 60000));
}

async function safeRead(recordType: any, startIso: string, endIso: string): Promise<any[]> {
  try {
    const res = await readRecords(recordType, {
      timeRangeFilter: { operator: "between", startTime: startIso, endTime: endIso },
    });
    return (res as any)?.records ?? [];
  } catch {
    // Gracefully skip record types unsupported or not granted on this device.
    return [];
  }
}

export async function collectRecentRecords(daysBack = 30): Promise<WearableRecordInput[]> {
  const end = new Date();
  const start = new Date(end.getTime() - daysBack * 86_400_000);
  const startIso = start.toISOString();
  const endIso = end.toISOString();
  const tz = tzName();
  const out: WearableRecordInput[] = [];

  // Aggregate daily step counts by local date + origin to avoid double-counting raw intervals.
  const stepsByDay = new Map<string, { day: string; origin: string; total: number }>();
  for (const r of await safeRead("Steps", startIso, endIso)) {
    const origin = originOf(r);
    const day = String(r.startTime).slice(0, 10);
    const key = `${origin}|${day}`;
    const prev = stepsByDay.get(key) ?? { day, origin, total: 0 };
    prev.total += Number(r.count || 0);
    stepsByDay.set(key, prev);
  }
  for (const s of stepsByDay.values()) {
    if (s.total <= 0) continue;
    out.push({
      metric_id: "steps_daily",
      value: String(Math.round(s.total)),
      unit: "count",
      source_name: s.origin,
      effective_start_datetime: `${s.day}T00:00:00Z`,
      effective_end_datetime: `${s.day}T23:59:59Z`,
      timezone: tz,
      raw_ref: `hc:Steps:${s.day}`,
    });
  }

  for (const r of await safeRead("ActiveCaloriesBurned", startIso, endIso)) {
    const kcal = r?.energy?.inKilocalories;
    if (kcal == null) continue;
    out.push({
      metric_id: "active_calories_daily",
      value: String(Math.round(kcal)),
      unit: "kcal",
      source_name: originOf(r),
      effective_start_datetime: r.startTime,
      effective_end_datetime: r.endTime,
      timezone: tz,
      raw_ref: `hc:ActiveCaloriesBurned:${r?.metadata?.id ?? ""}`,
    });
  }

  for (const r of await safeRead("Distance", startIso, endIso)) {
    const meters = r?.distance?.inMeters;
    if (meters == null) continue;
    out.push({
      metric_id: "distance_m_daily",
      value: String(Math.round(meters)),
      unit: "m",
      source_name: originOf(r),
      effective_start_datetime: r.startTime,
      effective_end_datetime: r.endTime,
      timezone: tz,
      raw_ref: `hc:Distance:${r?.metadata?.id ?? ""}`,
    });
  }

  for (const r of await safeRead("ExerciseSession", startIso, endIso)) {
    const mins = minutesBetween(r.startTime, r.endTime);
    if (mins <= 0) continue;
    out.push({
      metric_id: "exercise_minutes_daily",
      value: String(mins),
      unit: "min",
      source_name: originOf(r),
      effective_start_datetime: r.startTime,
      effective_end_datetime: r.endTime,
      timezone: tz,
      raw_ref: `hc:ExerciseSession:${r?.metadata?.id ?? ""}`,
    });
  }

  for (const r of await safeRead("SleepSession", startIso, endIso)) {
    const mins = minutesBetween(r.startTime, r.endTime);
    if (mins <= 0) continue;
    const origin = originOf(r);
    out.push({
      metric_id: "sleep_duration_min",
      value: String(mins),
      unit: "min",
      source_name: origin,
      effective_start_datetime: r.startTime,
      effective_end_datetime: r.endTime,
      timezone: tz,
      raw_ref: `hc:SleepSession:${r?.metadata?.id ?? ""}`,
    });
  }

  for (const r of await safeRead("RestingHeartRate", startIso, endIso)) {
    if (r?.beatsPerMinute == null) continue;
    out.push({
      metric_id: "resting_hr_bpm",
      value: String(Math.round(r.beatsPerMinute)),
      unit: "bpm",
      source_name: originOf(r),
      effective_start_datetime: r.time,
      timezone: tz,
      raw_ref: `hc:RestingHeartRate:${r?.metadata?.id ?? ""}`,
    });
  }

  for (const r of await safeRead("HeartRateVariabilityRmssd", startIso, endIso)) {
    if (r?.heartRateVariabilityMillis == null) continue;
    out.push({
      metric_id: "hrv_rmssd_ms",
      value: String(Math.round(r.heartRateVariabilityMillis * 10) / 10),
      unit: "ms",
      source_name: originOf(r),
      effective_start_datetime: r.time,
      timezone: tz,
      raw_ref: `hc:HRV:${r?.metadata?.id ?? ""}`,
    });
  }

  for (const r of await safeRead("Weight", startIso, endIso)) {
    const kg = r?.weight?.inKilograms;
    if (kg == null) continue;
    out.push({
      metric_id: "weight_kg",
      value: String(Math.round(kg * 10) / 10),
      unit: "kg",
      source_name: originOf(r),
      effective_start_datetime: r.time,
      timezone: tz,
      raw_ref: `hc:Weight:${r?.metadata?.id ?? ""}`,
    });
  }

  for (const r of await safeRead("Height", startIso, endIso)) {
    const m = r?.height?.inMeters;
    if (m == null) continue;
    out.push({
      metric_id: "height_cm",
      value: String(Math.round(m * 1000) / 10),
      unit: "cm",
      source_name: originOf(r),
      effective_start_datetime: r.time,
      timezone: tz,
      raw_ref: `hc:Height:${r?.metadata?.id ?? ""}`,
    });
  }

  for (const r of await safeRead("BodyFat", startIso, endIso)) {
    if (r?.percentage == null) continue;
    out.push({
      metric_id: "body_fat_pct",
      value: String(Math.round(r.percentage * 10) / 10),
      unit: "%",
      source_name: originOf(r),
      effective_start_datetime: r.time,
      timezone: tz,
      raw_ref: `hc:BodyFat:${r?.metadata?.id ?? ""}`,
    });
  }

  for (const r of await safeRead("Vo2Max", startIso, endIso)) {
    if (r?.vo2MillilitersPerMinuteKilogram == null) continue;
    out.push({
      metric_id: "vo2max",
      value: String(Math.round(r.vo2MillilitersPerMinuteKilogram * 10) / 10),
      unit: "mL/kg/min",
      source_name: originOf(r),
      effective_start_datetime: r.time,
      timezone: tz,
      raw_ref: `hc:Vo2Max:${r?.metadata?.id ?? ""}`,
    });
  }

  for (const r of await safeRead("BloodPressure", startIso, endIso)) {
    const sys = r?.systolic?.inMillimetersOfMercury;
    const dia = r?.diastolic?.inMillimetersOfMercury;
    const origin = originOf(r);
    if (sys != null) {
      out.push({
        metric_id: "bp_systolic_mmhg",
        value: String(Math.round(sys)),
        unit: "mmHg",
        source_name: origin,
        effective_start_datetime: r.time,
        timezone: tz,
        raw_ref: `hc:BloodPressure:${r?.metadata?.id ?? ""}`,
      });
    }
    if (dia != null) {
      out.push({
        metric_id: "bp_diastolic_mmhg",
        value: String(Math.round(dia)),
        unit: "mmHg",
        source_name: origin,
        effective_start_datetime: r.time,
        timezone: tz,
        raw_ref: `hc:BloodPressure:${r?.metadata?.id ?? ""}`,
      });
    }
  }

  for (const r of await safeRead("OxygenSaturation", startIso, endIso)) {
    if (r?.percentage == null) continue;
    out.push({
      metric_id: "spo2_pct",
      value: String(Math.round(r.percentage * 10) / 10),
      unit: "%",
      source_name: originOf(r),
      effective_start_datetime: r.time,
      timezone: tz,
      raw_ref: `hc:SpO2:${r?.metadata?.id ?? ""}`,
    });
  }

  for (const r of await safeRead("RespiratoryRate", startIso, endIso)) {
    if (r?.rate == null) continue;
    out.push({
      metric_id: "respiratory_rate_bpm",
      value: String(Math.round(r.rate * 10) / 10),
      unit: "breaths/min",
      source_name: originOf(r),
      effective_start_datetime: r.time,
      timezone: tz,
      raw_ref: `hc:RespiratoryRate:${r?.metadata?.id ?? ""}`,
    });
  }

  for (const r of await safeRead("BloodGlucose", startIso, endIso)) {
    const mgdl = r?.level?.inMilligramsPerDeciliter;
    if (mgdl == null) continue;
    out.push({
      metric_id: "blood_glucose_mgdl",
      value: String(Math.round(mgdl * 10) / 10),
      unit: "mg/dL",
      source_name: originOf(r),
      effective_start_datetime: r.time,
      timezone: tz,
      raw_ref: `hc:BloodGlucose:${r?.metadata?.id ?? ""}`,
    });
  }

  return out;
}
