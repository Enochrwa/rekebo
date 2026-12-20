import * as Network from 'expo-network';
import { useEffect, useState } from 'react';
import { Text, View } from 'react-native';
import { useI18n } from './i18n';
import { useTheme } from '@/ui';

/** "Reachable" matters more than "connected": a Wi-Fi without internet is still offline for us. */
export async function isOnline(): Promise<boolean> {
  try {
    const s = await Network.getNetworkStateAsync();
    return s.isConnected !== false && s.isInternetReachable !== false;
  } catch {
    return true; // unknown: try, and let the request fail honestly
  }
}

/** Calls `cb` every time the phone regains a connection. Returns the unsubscribe function. */
export function onRegainedConnection(cb: () => void): () => void {
  let was: boolean | null = null;
  const sub = Network.addNetworkStateListener((s) => {
    const now = s.isConnected !== false && s.isInternetReachable !== false;
    if (now && was === false) cb();
    was = now;
  });
  return () => sub.remove();
}

export function useOnline(): boolean {
  const [online, setOnline] = useState(true);
  useEffect(() => {
    let live = true;
    void isOnline().then((v) => { if (live) setOnline(v); });
    const sub = Network.addNetworkStateListener((s) => setOnline(s.isConnected !== false && s.isInternetReachable !== false));
    return () => { live = false; sub.remove(); };
  }, []);
  return online;
}

/** Thin bar under the status bar; actions are saved, so it says so. */
export function ConnectivityBanner() {
  const online = useOnline();
  const { t } = useI18n();
  const th = useTheme();
  if (online) return null;
  return (
    <View accessibilityRole="alert" accessibilityLiveRegion="polite" testID="offline-banner" style={{ backgroundColor: th.text, paddingVertical: 6, paddingHorizontal: 12 }}>
      <Text style={{ color: th.surface, textAlign: 'center' }}>{t('common.offline')}</Text>
    </View>
  );
}
