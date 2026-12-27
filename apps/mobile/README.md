# YouthCraft Sync — Android Companion App

Focused Android app (React Native / Expo Dev Build) that signs into YouthCraft, reads available metrics from **Android Health Connect** (phone + paired smartwatches), and uploads deduplicated observations to the backend API (`POST /api/v1/wearables/sync`).

## Screens
1. **Sign In** — Email/password login (`@youthcraft/core`), token stored encrypted in Android Keystore via `expo-secure-store`.
2. **Sync** — Requests Health Connect read permissions, pulls the last 30 days of supported Tier 1 + Tier 2 records (gracefully skipping unavailable sensors), and uploads in deduplicated batches.
3. **Data** — View every synced watch/phone reading and edit any value via audited immutable corrections.
4. **Settings** — Enable/disable individual metric groups and toggle Mission auto-fill.

## Build an Installable APK (No Local Android Studio Required)

Because Health Connect requires native Android manifest permissions, build using **EAS Build** (free tier works):

```bash
cd apps/mobile
npm install -g eas-cli
eas login
eas build -p android --profile preview
```

Download the generated `.apk` link onto your Android phone and install it (allow *Install unknown apps* if prompted).

To point at a different backend URL, set `EXPO_PUBLIC_API_URL` in `eas.json` or your shell (defaults to `https://theyouthcraft-app-api.onrender.com`).

## Local Android Studio Build (Optional)

If you have JDK 17 + Android Studio + `ANDROID_HOME` configured:

```bash
cd apps/mobile
npx expo prebuild --platform android
npx expo run:android
```
