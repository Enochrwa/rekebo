import Constants from 'expo-constants';
import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';
import { createAuthManager, type AuthManager, type TokenStorage } from '@rekebo/api-client';
import { getCurrentLocale } from './i18n';

const KEY = 'rekebo.refresh_token';

/** The refresh token is the only long-lived secret on the device: Keystore/Keychain only. */
export const secureTokenStorage: TokenStorage = {
  get: () => SecureStore.getItemAsync(KEY),
  set: (token) => SecureStore.setItemAsync(KEY, token),
  clear: () => SecureStore.deleteItemAsync(KEY),
};

export function apiBaseUrl(): string {
  const fromEnv = process.env.EXPO_PUBLIC_API_URL;
  // The Android emulator reaches the host machine at 10.0.2.2.
  return (fromEnv ?? Platform.select({ android: 'http://10.0.2.2:8000', default: 'http://localhost:8000' })).replace(/\/$/, '');
}

/** The public website, for links the app opens or shares. Never the API's address. */
export function webBaseUrl(): string {
  return (process.env.EXPO_PUBLIC_WEB_URL || 'https://rekebo.com').replace(/\/$/, '');
}

export const appVersion = (): string => Constants.expoConfig?.version ?? '0.1.0';
export const deviceLabel = (): string => Constants.deviceName ?? `${Platform.OS} device`;

export function createMobileAuth(storage: TokenStorage = secureTokenStorage): AuthManager {
  return createAuthManager({
    mode: 'mobile',
    baseUrl: apiBaseUrl(),
    clientId: `mobile/${appVersion()} (${Platform.OS} ${String(Platform.Version)})`,
    getLocale: getCurrentLocale,
    storage,
  });
}
