import * as SecureStore from "expo-secure-store";
import { createYouthCraftClient } from "@youthcraft/core";

const TOKEN_KEY = "yc_mobile_access_token";
const DEFAULT_API = "https://theyouthcraft-app-api.onrender.com";

let cachedToken: string | null = null;

export async function loadStoredToken(): Promise<string | null> {
  cachedToken = await SecureStore.getItemAsync(TOKEN_KEY);
  return cachedToken;
}

export async function saveStoredToken(token: string | null): Promise<void> {
  cachedToken = token;
  if (token) {
    await SecureStore.setItemAsync(TOKEN_KEY, token);
  } else {
    await SecureStore.deleteItemAsync(TOKEN_KEY);
  }
}

export const API_BASE_URL = process.env.EXPO_PUBLIC_API_URL || DEFAULT_API;

export const api = createYouthCraftClient({
  baseUrl: API_BASE_URL,
  getToken: () => cachedToken,
});
