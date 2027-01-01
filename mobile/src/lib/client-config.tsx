import * as SecureStore from 'expo-secure-store';
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { Linking, Text, View } from 'react-native';
import { apiBaseUrl, appVersion } from './api';
import { useI18n } from './i18n';
import { isOlder } from './semver';
import { Button, Heading, Muted, useTheme } from '@/ui';

/** What `GET /v1/meta/client-config` returns. `store_url` arrives with Sprint 9, so it is optional here. */
export interface ClientConfig {
  min_supported_version: { web?: string; mobile?: string };
  flags: Record<string, unknown>;
  maintenance_message?: string | null;
  store_url?: string | null;
  latest_version?: { mobile?: string | null };
}

export interface Flags {
  push: boolean;
  outbox: boolean;
  shopMode: boolean;
  billingPay: boolean;
  resumableUploads: boolean;
  voice: boolean;
  companionProbe: boolean;
  feed: boolean;
}

const CACHE_KEY = 'rekebo.client_config';
const FALLBACK_STORE = 'https://play.google.com/store/apps/details?id=com.rekebo.app';
export const EMPTY_CONFIG: ClientConfig = { min_supported_version: {}, flags: {} };

/** A flag is on unless the server says `false`: a missing key must never switch a feature off. */
export function flagsOf(config: ClientConfig | null): Flags {
  const f = config?.flags ?? {};
  return { push: f['push'] !== false, outbox: f['outbox'] !== false, shopMode: f['shop_mode'] !== false, resumableUploads: f['resumable_uploads'] !== false, billingPay: f['billing_pay'] === true, voice: f['voice'] === true, companionProbe: f['companion_probe'] === true, feed: f['feed'] === true };
}

/** A newer build exists on the store but this one still works: a gentle, dismissible nudge. */
export const updateAvailable = (config: ClientConfig | null, version: string): boolean =>
  !updateRequired(config, version) && isOlder(version, config?.latest_version?.mobile);

export const updateRequired = (config: ClientConfig | null, version: string): boolean =>
  isOlder(version, config?.min_supported_version?.mobile);

function parse(raw: unknown): ClientConfig | null {
  if (!raw || typeof raw !== 'object') return null;
  const r = raw as Partial<ClientConfig>;
  if (!r.min_supported_version || typeof r.min_supported_version !== 'object') return null;
  return {
    min_supported_version: r.min_supported_version,
    flags: r.flags && typeof r.flags === 'object' ? r.flags : {},
    maintenance_message: typeof r.maintenance_message === 'string' ? r.maintenance_message : null,
    store_url: typeof r.store_url === 'string' ? r.store_url : null,
    latest_version: r.latest_version && typeof r.latest_version === 'object' ? r.latest_version : {},
  };
}

export async function readCachedConfig(): Promise<ClientConfig | null> {
  try {
    const raw = await SecureStore.getItemAsync(CACHE_KEY);
    return raw ? parse(JSON.parse(raw)) : null;
  } catch {
    return null;
  }
}

/** Fails open: offline or a broken response keeps the last good value (or none), never blocks the app. */
export async function loadClientConfig(fetcher: typeof fetch = fetch): Promise<ClientConfig | null> {
  try {
    const res = await fetcher(`${apiBaseUrl()}/v1/meta/client-config`, { headers: { Accept: 'application/json' } });
    if (!res.ok) return null;
    const fresh = parse(await res.json());
    if (fresh) await SecureStore.setItemAsync(CACHE_KEY, JSON.stringify(fresh)).catch(() => undefined);
    return fresh;
  } catch {
    return null;
  }
}

interface Ctx {
  config: ClientConfig | null;
  flags: Flags;
}
const ConfigCtx = createContext<Ctx>({ config: null, flags: flagsOf(null) });

export const useClientConfig = (): ClientConfig | null => useContext(ConfigCtx).config;
export const useFlags = (): Flags => useContext(ConfigCtx).flags;

/** Home-screen banner for `updateAvailable`; hidden for the rest of the session once dismissed. */
export function UpdateAvailableBanner({ version = appVersion() }: { version?: string }) {
  const { t } = useI18n();
  const config = useClientConfig();
  const [hidden, setHidden] = useState(false);
  if (hidden || !updateAvailable(config, version)) return null;
  return (
    <View style={{ gap: 8 }} testID="update-available">
      <Muted>{t('gate.update.available')}</Muted>
      <Button title={t('gate.update.action')} onPress={() => void Linking.openURL(config?.store_url || FALLBACK_STORE)} testID="update-open-store" />
      <Button title={t('gate.update.later')} variant="ghost" onPress={() => setHidden(true)} testID="update-later" />
    </View>
  );
}

function UpdateRequiredScreen({ url }: { url: string }) {
  const { t } = useI18n();
  const th = useTheme();
  return (
    <View style={{ flex: 1, backgroundColor: th.surface, padding: 24, justifyContent: 'center', gap: 16 }} testID="update-required">
      <Heading>{t('gate.update.title')}</Heading>
      <Muted>{t('gate.update.body')}</Muted>
      <Button title={t('gate.update.action')} onPress={() => void Linking.openURL(url)} testID="open-store" />
    </View>
  );
}

function MaintenanceScreen({ message }: { message: string }) {
  const { t } = useI18n();
  const th = useTheme();
  return (
    <View style={{ flex: 1, backgroundColor: th.surface, padding: 24, justifyContent: 'center', gap: 16 }} testID="maintenance">
      <Heading>{t('gate.maintenance.title')}</Heading>
      <Text accessibilityRole="alert" style={{ color: th.text, fontSize: 16 }}>{message}</Text>
      <Muted>{t('gate.maintenance.body')}</Muted>
    </View>
  );
}

/** Blocks the app when this build is too old or the platform is in maintenance; otherwise renders the app. */
export function ClientConfigGate({ children, version = appVersion(), initial = null }: { children: ReactNode; version?: string; initial?: ClientConfig | null }) {
  const [config, setConfig] = useState<ClientConfig | null>(initial);
  useEffect(() => {
    let live = true;
    void (async () => {
      const cached = await readCachedConfig();
      if (live && cached) setConfig((c) => c ?? cached);
      const fresh = await loadClientConfig();
      if (live && fresh) setConfig(fresh);
    })();
    return () => { live = false; };
  }, []);
  const value = useMemo<Ctx>(() => ({ config, flags: flagsOf(config) }), [config]);
  if (updateRequired(config, version)) {
    return <UpdateRequiredScreen url={config?.store_url || FALLBACK_STORE} />;
  }
  if (config?.maintenance_message) return <MaintenanceScreen message={config.maintenance_message} />;
  return <ConfigCtx.Provider value={value}>{children}</ConfigCtx.Provider>;
}
