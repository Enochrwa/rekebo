import Constants from 'expo-constants';
import * as Device from 'expo-device';
import * as Notifications from 'expo-notifications';
import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';
import type { AuthManager } from '@rekebo/api-client';
import { appVersion } from '../api';
import { call } from '../call';

const KEY = 'rekebo.push_registration';
const PROMPT_KEY = 'rekebo.push_prompt_dismissed';
const REFRESH_AFTER_MS = 7 * 24 * 3600 * 1000;

export type Locale = 'rw' | 'en' | 'fr';
export type PermissionState = 'granted' | 'denied' | 'undetermined';

/** What we last told the server. The token itself is not a secret, but it is not shown or logged. */
export interface Stored { id: string; token: string; locale: Locale; version: string; at: number }

export async function readStored(): Promise<Stored | null> {
  try {
    const raw = await SecureStore.getItemAsync(KEY);
    return raw ? (JSON.parse(raw) as Stored) : null;
  } catch {
    return null;
  }
}
const writeStored = (s: Stored) => SecureStore.setItemAsync(KEY, JSON.stringify(s));

export async function permissionState(): Promise<PermissionState> {
  try {
    const p = await Notifications.getPermissionsAsync();
    if (p.granted) return 'granted';
    return p.status === 'denied' && p.canAskAgain === false ? 'denied' : 'undetermined';
  } catch {
    return 'undetermined';
  }
}

export async function askPermission(): Promise<PermissionState> {
  try {
    const p = await Notifications.requestPermissionsAsync();
    return p.granted ? 'granted' : p.canAskAgain === false ? 'denied' : 'undetermined';
  } catch {
    return 'undetermined';
  }
}

/** Android needs channels before the first alert; created once, safe to repeat. */
export async function ensureChannels(): Promise<void> {
  if (Platform.OS !== 'android') return;
  await Notifications.setNotificationChannelAsync('default', { name: 'Rekebo', importance: Notifications.AndroidImportance.DEFAULT });
  await Notifications.setNotificationChannelAsync('messages', { name: 'Messages', importance: Notifications.AndroidImportance.HIGH });
}

export function projectId(): string | null {
  const extra = Constants.expoConfig?.extra as { eas?: { projectId?: string } } | undefined;
  return extra?.eas?.projectId ?? null;
}

/** null when this build cannot get a token (simulator, no EAS project in dev): never an error. */
export async function currentExpoToken(): Promise<string | null> {
  const id = projectId();
  if (!id || !Device.isDevice) return null;
  try {
    return (await Notifications.getExpoPushTokenAsync({ projectId: id })).data;
  } catch {
    return null;
  }
}

export type RegisterResult = 'registered' | 'unchanged' | 'no_permission' | 'no_token' | 'failed';

/** Registers (or refreshes) this phone. Re-sends when the token, language or app version changed. */
export async function ensureRegistered(auth: AuthManager, locale: Locale, now: number = Date.now()): Promise<RegisterResult> {
  if ((await permissionState()) !== 'granted') return 'no_permission';
  await ensureChannels().catch(() => undefined);
  const token = await currentExpoToken();
  if (!token) return 'no_token';
  const prev = await readStored();
  const version = appVersion();
  if (prev && prev.token === token && prev.locale === locale && prev.version === version && now - prev.at < REFRESH_AFTER_MS) return 'unchanged';
  try {
    const row = await call(auth.client.POST('/v1/me/push-tokens', { body: { token, platform: Platform.OS === 'ios' ? 'ios' : 'android', app_version: version, locale } }));
    await writeStored({ id: row.id, token, locale, version, at: now });
    return 'registered';
  } catch {
    return 'failed';
  }
}

/** Sign-out: stop alerts for this phone first. A failure must never trap the person in the app. */
export async function unregisterPush(auth: AuthManager): Promise<void> {
  const prev = await readStored();
  if (!prev) return;
  try {
    await call(auth.client.DELETE('/v1/me/push-tokens/{token_id}', { params: { path: { token_id: prev.id } } }));
  } catch {
    // the server drops dead tokens on the next failed send
  }
  await SecureStore.deleteItemAsync(KEY).catch(() => undefined);
}

export const promptDismissed = async (): Promise<boolean> => (await SecureStore.getItemAsync(PROMPT_KEY).catch(() => null)) === '1';
export const dismissPrompt = async (): Promise<void> => SecureStore.setItemAsync(PROMPT_KEY, '1').catch(() => undefined);
