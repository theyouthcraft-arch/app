import { useEffect, useState } from "react";
import {
  ActivityIndicator,
  Modal,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { StatusBar } from "expo-status-bar";
import type {
  Observation,
  User,
  WearableCatalog,
  WearableConnection,
  WearableSyncResult,
} from "@youthcraft/core";
import { api, loadStoredToken, saveStoredToken } from "./src/lib/api";
import {
  collectRecentRecords,
  countGrantedPermissions,
  ensureHealthConnectReady,
  requestAllReadPermissions,
} from "./src/lib/healthConnect";

type Screen = "sync" | "data" | "settings";

export default function App() {
  const [booting, setBooting] = useState(true);
  const [user, setUser] = useState<User | null>(null);
  const [screen, setScreen] = useState<Screen>("sync");

  // Auth form
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [authError, setAuthError] = useState<string | null>(null);
  const [authBusy, setAuthBusy] = useState(false);

  // Sync state
  const [conn, setConn] = useState<WearableConnection | null>(null);
  const [catalog, setCatalog] = useState<WearableCatalog | null>(null);
  const [observations, setObservations] = useState<Observation[]>([]);
  const [grantedCount, setGrantedCount] = useState<number>(0);
  const [syncBusy, setSyncBusy] = useState(false);
  const [syncStatus, setSyncStatus] = useState<string | null>(null);
  const [lastResult, setLastResult] = useState<WearableSyncResult | null>(null);

  // Edit modal
  const [editing, setEditing] = useState<Observation | null>(null);
  const [editVal, setEditVal] = useState("");
  const [editReason, setEditReason] = useState("");

  async function refreshDashboard() {
    const [conns, cat, obs] = await Promise.all([
      api.listConnections(),
      api.wearableCatalog(),
      api.listWearableObservations(),
    ]);
    setConn(conns.find((c) => c.status === "active") ?? null);
    setCatalog(cat);
    setObservations(obs);
    try {
      setGrantedCount(await countGrantedPermissions());
    } catch {
      // ignore if Health Connect not ready yet
    }
  }

  useEffect(() => {
    (async () => {
      try {
        const tok = await loadStoredToken();
        if (tok) {
          const me = await api.me();
          setUser(me);
          await refreshDashboard();
        }
      } catch {
        await saveStoredToken(null);
      } finally {
        setBooting(false);
      }
    })();
  }, []);

  async function handleLogin() {
    setAuthError(null);
    setAuthBusy(true);
    try {
      const res = await api.login(email.trim(), password);
      await saveStoredToken(res.access_token);
      setUser(res.user);
      await refreshDashboard();
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Sign-in failed");
    } finally {
      setAuthBusy(false);
    }
  }

  async function handleLogout() {
    await saveStoredToken(null);
    setUser(null);
    setConn(null);
    setObservations([]);
    setLastResult(null);
  }

  async function handleConnectAndSync() {
    setSyncBusy(true);
    setSyncStatus("Checking Health Connect…");
    try {
      const ready = await ensureHealthConnectReady();
      if (!ready.ok) {
        setSyncStatus(ready.reason || "Health Connect unavailable.");
        return;
      }
      const granted = await requestAllReadPermissions();
      setGrantedCount(granted);
      if (granted === 0) {
        setSyncStatus("No Health Connect read permissions granted.");
        return;
      }

      let activeConn = conn;
      if (!activeConn) {
        activeConn = await api.authorizeHealthConnect("Android Phone (Health Connect)");
        setConn(activeConn);
      }

      setSyncStatus("Reading last 30 days of watch & phone data…");
      const records = await collectRecentRecords(30);
      if (records.length === 0) {
        setSyncStatus("No readings found in Health Connect yet.");
        return;
      }

      setSyncStatus(`Uploading ${records.length} records…`);
      // Send in chunks of 250 records
      let inserted = 0;
      let deduped = 0;
      let skipped = 0;
      let missionUpdates = 0;
      let lastSynced = "";
      for (let i = 0; i < records.length; i += 250) {
        const res = await api.syncWearables({
          connection_id: activeConn.id,
          records: records.slice(i, i + 250),
        });
        inserted += res.inserted;
        deduped += res.deduped;
        skipped += res.skipped_disabled;
        missionUpdates += res.mission_updates;
        lastSynced = res.last_synced_at;
      }
      setLastResult({
        ok: true,
        inserted,
        deduped,
        skipped_disabled: skipped,
        mission_updates: missionUpdates,
        last_synced_at: lastSynced,
      });
      setSyncStatus(`Synced ${inserted} new readings (${deduped} already up to date).`);
      await refreshDashboard();
    } catch (err) {
      setSyncStatus(err instanceof Error ? err.message : "Sync failed.");
    } finally {
      setSyncBusy(false);
    }
  }

  async function toggleGroup(groupId: string) {
    if (!conn) return;
    const next = !(conn.settings.enabled_groups[groupId] ?? true);
    const updated = await api.updateConnectionSettings(conn.id, {
      enabled_groups: { ...conn.settings.enabled_groups, [groupId]: next },
    });
    setConn(updated);
  }

  async function toggleAutoFill() {
    if (!conn) return;
    const updated = await api.updateConnectionSettings(conn.id, {
      auto_fill_missions: !conn.settings.auto_fill_missions,
    });
    setConn(updated);
  }

  async function saveEdit() {
    if (!editing) return;
    await api.correctObservation(editing.id, {
      value: editVal,
      reason: editReason || "Edited from Android app",
    });
    setEditing(null);
    setEditReason("");
    await refreshDashboard();
  }

  if (booting) {
    return (
      <SafeAreaView style={s.center}>
        <ActivityIndicator size="large" color="#176b55" />
      </SafeAreaView>
    );
  }

  if (!user) {
    return (
      <SafeAreaView style={s.container}>
        <StatusBar style="dark" />
        <View style={s.authCard}>
          <View style={s.logo}>
            <Text style={s.logoText}>Y</Text>
          </View>
          <Text style={s.title}>YouthCraft Sync</Text>
          <Text style={s.subtitle}>Craft a Younger You. Gain Life Days.</Text>
          <Text style={s.hint}>
            Sign in with your YouthCraft account to sync watch &amp; phone stats from Android Health Connect.
          </Text>

          {authError && <Text style={s.errorBox}>{authError}</Text>}

          <TextInput
            style={s.input}
            placeholder="Email"
            autoCapitalize="none"
            keyboardType="email-address"
            value={email}
            onChangeText={setEmail}
          />
          <TextInput
            style={s.input}
            placeholder="Password"
            secureTextEntry
            value={password}
            onChangeText={setPassword}
          />
          <TouchableOpacity style={s.primaryBtn} onPress={handleLogin} disabled={authBusy}>
            <Text style={s.primaryBtnText}>{authBusy ? "Signing in…" : "Sign In"}</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={s.container}>
      <StatusBar style="dark" />
      <View style={s.header}>
        <View>
          <Text style={s.brand}>YouthCraft Sync</Text>
          <Text style={s.smallMuted}>{user.email}</Text>
        </View>
        <TouchableOpacity onPress={handleLogout} style={s.ghostBtn}>
          <Text style={s.ghostBtnText}>Sign out</Text>
        </TouchableOpacity>
      </View>

      <View style={s.tabs}>
        {(
          [
            ["sync", "Sync"],
            ["data", `Data (${observations.length})`],
            ["settings", "Settings"],
          ] as [Screen, string][]
        ).map(([id, label]) => (
          <TouchableOpacity
            key={id}
            onPress={() => setScreen(id)}
            style={[s.tab, screen === id && s.tabActive]}
          >
            <Text style={[s.tabText, screen === id && s.tabTextActive]}>{label}</Text>
          </TouchableOpacity>
        ))}
      </View>

      <ScrollView contentContainerStyle={s.body}>
        {screen === "sync" && (
          <View style={s.card}>
            <Text style={s.kicker}>ANDROID HEALTH CONNECT</Text>
            <Text style={s.cardTitle}>
              {conn ? "Connected & ready" : "Connect your watch & phone"}
            </Text>
            <Text style={s.smallMuted}>
              Permissions granted: {grantedCount} · Last sync:{" "}
              {conn?.last_synced_at ? new Date(conn.last_synced_at).toLocaleString() : "Never"}
            </Text>

            <TouchableOpacity
              style={[s.primaryBtn, { marginTop: 18 }]}
              onPress={handleConnectAndSync}
              disabled={syncBusy}
            >
              <Text style={s.primaryBtnText}>{syncBusy ? "Syncing…" : "Sync Now"}</Text>
            </TouchableOpacity>

            {syncStatus && <Text style={s.statusBox}>{syncStatus}</Text>}

            {lastResult && (
              <View style={s.statRow}>
                <View style={s.statBox}>
                  <Text style={s.statVal}>{lastResult.inserted}</Text>
                  <Text style={s.statLbl}>New</Text>
                </View>
                <View style={s.statBox}>
                  <Text style={s.statVal}>{lastResult.deduped}</Text>
                  <Text style={s.statLbl}>Unchanged</Text>
                </View>
                <View style={s.statBox}>
                  <Text style={s.statVal}>{lastResult.mission_updates}</Text>
                  <Text style={s.statLbl}>Missions</Text>
                </View>
              </View>
            )}
          </View>
        )}

        {screen === "data" && (
          <View style={s.card}>
            <Text style={s.cardTitle}>Synced Readings</Text>
            <Text style={[s.smallMuted, { marginBottom: 12 }]}>
              Tap Edit on any reading to record an audited correction.
            </Text>
            {observations.length === 0 ? (
              <Text style={s.smallMuted}>No synced watch or phone readings yet.</Text>
            ) : (
              observations.slice(0, 60).map((o) => (
                <View key={o.id} style={s.obsRow}>
                  <View style={{ flex: 1 }}>
                    <Text style={s.obsMetric}>
                      {o.metric_id} · {o.value} {o.unit_source}
                    </Text>
                    <Text style={s.obsMeta}>
                      {o.effective_start_datetime.slice(0, 10)} · {o.source_name} · v{o.revision}
                    </Text>
                  </View>
                  <TouchableOpacity
                    onPress={() => {
                      setEditing(o);
                      setEditVal(o.value);
                      setEditReason("");
                    }}
                    style={s.ghostBtn}
                  >
                    <Text style={s.ghostBtnText}>Edit</Text>
                  </TouchableOpacity>
                </View>
              ))
            )}
          </View>
        )}

        {screen === "settings" && (
          <View style={s.card}>
            <Text style={s.cardTitle}>Sync Settings</Text>
            {!conn ? (
              <Text style={s.smallMuted}>Run Sync Now once to configure metric groups.</Text>
            ) : (
              <>
                <View style={s.switchRow}>
                  <View style={{ flex: 1 }}>
                    <Text style={s.obsMetric}>Auto-fill Mission check-ins</Text>
                    <Text style={s.obsMeta}>Update matching daily step, sleep &amp; exercise missions</Text>
                  </View>
                  <Switch
                    value={conn.settings.auto_fill_missions}
                    onValueChange={toggleAutoFill}
                    trackColor={{ true: "#176b55" }}
                  />
                </View>

                {(catalog?.groups ?? []).map((g) => (
                  <View key={g.id} style={s.switchRow}>
                    <Text style={s.obsMetric}>{g.name}</Text>
                    <Switch
                      value={conn.settings.enabled_groups[g.id] ?? true}
                      onValueChange={() => toggleGroup(g.id)}
                      trackColor={{ true: "#176b55" }}
                    />
                  </View>
                ))}
              </>
            )}
          </View>
        )}
      </ScrollView>

      <Modal visible={!!editing} transparent animationType="fade">
        <View style={s.modalBg}>
          <View style={s.modalCard}>
            <Text style={s.cardTitle}>Edit {editing?.metric_id}</Text>
            <TextInput
              style={s.input}
              value={editVal}
              onChangeText={setEditVal}
              keyboardType="numeric"
              placeholder="Value"
            />
            <TextInput
              style={s.input}
              value={editReason}
              onChangeText={setEditReason}
              placeholder="Reason for edit"
            />
            <View style={{ flexDirection: "row", gap: 10, justifyContent: "flex-end" }}>
              <TouchableOpacity style={s.ghostBtn} onPress={() => setEditing(null)}>
                <Text style={s.ghostBtnText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity style={[s.primaryBtn, { paddingHorizontal: 18 }]} onPress={saveEdit}>
                <Text style={s.primaryBtnText}>Save</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#fbfaf5" },
  center: { flex: 1, justifyContent: "center", alignItems: "center", backgroundColor: "#fbfaf5" },
  authCard: { flex: 1, justifyContent: "center", padding: 24 },
  logo: {
    width: 52,
    height: 52,
    borderRadius: 16,
    backgroundColor: "#176b55",
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 12,
    alignSelf: "center",
  },
  logoText: { color: "#fff", fontSize: 26, fontWeight: "800" },
  title: { fontSize: 28, fontWeight: "800", color: "#17332d", textAlign: "center" },
  subtitle: { fontSize: 14, color: "#176b55", fontWeight: "600", textAlign: "center", marginTop: 4 },
  hint: { fontSize: 13, color: "#5b706a", textAlign: "center", marginVertical: 16 },
  input: {
    backgroundColor: "#fff",
    borderColor: "#dce8e1",
    borderWidth: 1,
    borderRadius: 12,
    paddingHorizontal: 14,
    paddingVertical: 11,
    fontSize: 15,
    marginBottom: 10,
    color: "#17332d",
  },
  primaryBtn: {
    backgroundColor: "#176b55",
    borderRadius: 999,
    paddingVertical: 13,
    alignItems: "center",
  },
  primaryBtnText: { color: "#fff", fontWeight: "700", fontSize: 15 },
  errorBox: {
    backgroundColor: "#fef2f2",
    color: "#991b1b",
    padding: 10,
    borderRadius: 10,
    marginBottom: 10,
    fontSize: 13,
  },
  header: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingHorizontal: 18,
    paddingTop: 12,
    paddingBottom: 10,
    borderBottomWidth: 1,
    borderColor: "#dce8e1",
    backgroundColor: "#fff",
  },
  brand: { fontSize: 18, fontWeight: "800", color: "#17332d" },
  smallMuted: { fontSize: 12, color: "#5b706a" },
  ghostBtn: {
    borderWidth: 1,
    borderColor: "#dce8e1",
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 6,
    backgroundColor: "#fff",
  },
  ghostBtnText: { color: "#17332d", fontWeight: "600", fontSize: 12 },
  tabs: { flexDirection: "row", gap: 8, padding: 12, paddingBottom: 4 },
  tab: {
    flex: 1,
    paddingVertical: 8,
    borderRadius: 999,
    backgroundColor: "#fff",
    borderWidth: 1,
    borderColor: "#dce8e1",
    alignItems: "center",
  },
  tabActive: { backgroundColor: "#e8f5ee", borderColor: "#176b55" },
  tabText: { fontSize: 13, fontWeight: "600", color: "#5b706a" },
  tabTextActive: { color: "#104c3e" },
  body: { padding: 14 },
  card: {
    backgroundColor: "#fff",
    borderRadius: 20,
    padding: 18,
    borderWidth: 1,
    borderColor: "#dce8e1",
  },
  kicker: { fontSize: 11, fontWeight: "800", color: "#176b55", letterSpacing: 1.2 },
  cardTitle: { fontSize: 18, fontWeight: "700", color: "#17332d", marginTop: 4, marginBottom: 4 },
  statusBox: {
    marginTop: 14,
    padding: 12,
    borderRadius: 12,
    backgroundColor: "#e8f5ee",
    color: "#104c3e",
    fontSize: 13,
  },
  statRow: { flexDirection: "row", gap: 8, marginTop: 14 },
  statBox: {
    flex: 1,
    backgroundColor: "#fbfaf5",
    borderRadius: 14,
    padding: 12,
    alignItems: "center",
    borderWidth: 1,
    borderColor: "#dce8e1",
  },
  statVal: { fontSize: 22, fontWeight: "800", color: "#176b55" },
  statLbl: { fontSize: 11, color: "#5b706a", marginTop: 2 },
  obsRow: {
    flexDirection: "row",
    alignItems: "center",
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderColor: "#eef4f0",
  },
  obsMetric: { fontSize: 14, fontWeight: "600", color: "#17332d" },
  obsMeta: { fontSize: 11, color: "#5b706a", marginTop: 2 },
  switchRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderColor: "#eef4f0",
  },
  modalBg: {
    flex: 1,
    backgroundColor: "rgba(23,51,45,0.45)",
    justifyContent: "center",
    padding: 20,
  },
  modalCard: { backgroundColor: "#fff", borderRadius: 20, padding: 18 },
});
