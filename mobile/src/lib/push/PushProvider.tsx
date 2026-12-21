import * as Notifications from 'expo-notifications';
import { useRouter } from 'expo-router';
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { Pressable, Text } from 'react-native';
import { afterFirstPaint } from '../defer';
import { useAuthManager, useAuthState } from '@/auth/auth-provider';
import { useFlags } from '../client-config';
import { useI18n } from '../i18n';
import { push as go } from '../nav';
import { pathFromData } from './paths';
import { askPermission, dismissPrompt, ensureChannels, ensureRegistered, permissionState, promptDismissed, type Locale, type PermissionState } from './registration';
import { useTheme } from '@/ui';

interface PushCtx {
  permission: PermissionState;
  /** True once the rationale card may be shown: unknown permission, not dismissed, feature on. */
  canPrompt: boolean;
  enable: () => Promise<PermissionState>;
  dismiss: () => Promise<void>;
  refresh: () => Promise<void>;
}
const Ctx = createContext<PushCtx>({ permission: 'undetermined', canPrompt: false, enable: async () => 'undetermined', dismiss: async () => undefined, refresh: async () => undefined });
export const usePush = (): PushCtx => useContext(Ctx);

/** Alerts shown while the app is open appear as our own banner, not a system heads-up.
 * Set when the provider mounts (not at import), so screens that only show the prompt card load nothing native. */
let handlerSet = false;
function setForegroundHandler(): void {
  if (handlerSet) return;
  handlerSet = true;
  Notifications.setNotificationHandler({
    handleNotification: async () => ({ shouldShowBanner: false, shouldShowList: true, shouldPlaySound: false, shouldSetBadge: false }),
  });
}

let pending: string | null = null;
/** A tap that arrived before sign-in: opened once the person is in. */
export const rememberPath = (path: string | null): void => { pending = path; };
export const takePendingPath = (): string | null => { const p = pending; pending = null; return p; };

export function PushProvider({ children }: { children: ReactNode }) {
  const auth = useAuthManager();
  const { status } = useAuthState();
  const { locale, t } = useI18n();
  const th = useTheme();
  const router = useRouter();
  const flags = useFlags();
  const [permission, setPermission] = useState<PermissionState>('undetermined');
  const [dismissed, setDismissed] = useState(true); // hidden until we know
  const [banner, setBanner] = useState<{ path: string | null } | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const authed = status === 'authenticated';
  setForegroundHandler();
  const enabled = flags.push;

  const open = useCallback((path: string | null) => {
    if (!path) return;
    if (authed) go(router, path); else rememberPath(path);
  }, [authed, router]);

  const refresh = useCallback(async () => {
    const p = await permissionState();
    setPermission(p);
    if (authed && enabled && p === 'granted') await ensureRegistered(auth, locale as Locale);
  }, [auth, authed, enabled, locale]);

  useEffect(() => {
    if (!authed) return;
    // Not needed to draw the first screen: wait until it has painted (S10-04, slow phones).
    return afterFirstPaint(() => {
      void (async () => {
        setDismissed(await promptDismissed());
        await ensureChannels().catch(() => undefined);
        await refresh();
      })();
    });
  }, [authed, refresh]);

  // Opens what a tapped alert points at; a cold start is read once from the last response.
  useEffect(() => {
    const sub = Notifications.addNotificationResponseReceivedListener((r) => open(pathFromData(r.notification.request.content.data)));
    void Notifications.getLastNotificationResponseAsync().then((r) => { if (r) open(pathFromData(r.notification.request.content.data)); }).catch(() => undefined);
    return () => sub.remove();
  }, [open]);

  useEffect(() => {
    const sub = Notifications.addNotificationReceivedListener((n) => {
      setBanner({ path: pathFromData(n.request.content.data) });
      if (timer.current) clearTimeout(timer.current);
      timer.current = setTimeout(() => setBanner(null), 6000);
    });
    return () => { sub.remove(); if (timer.current) clearTimeout(timer.current); };
  }, []);

  // After sign-in, finish a tap that came first.
  useEffect(() => {
    if (!authed) return;
    const p = takePendingPath();
    if (p) go(router, p);
  }, [authed, router]);

  const value = useMemo<PushCtx>(() => ({
    permission,
    canPrompt: authed && enabled && permission === 'undetermined' && !dismissed,
    enable: async () => { const p = await askPermission(); setPermission(p); if (p === 'granted') await refresh(); return p; },
    dismiss: async () => { setDismissed(true); await dismissPrompt(); },
    refresh,
  }), [permission, authed, enabled, dismissed, refresh]);

  return (
    <Ctx.Provider value={value}>
      {children}
      {banner ? (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={t('pushNotif.banner')}
          testID="push-banner"
          onPress={() => { const p = banner.path; setBanner(null); open(p); }}
          style={{ position: 'absolute', top: 48, left: 12, right: 12, backgroundColor: th.text, borderRadius: 12, padding: 14 }}
        >
          <Text style={{ color: th.surface, fontWeight: '700' }}>{t('pushNotif.banner')}</Text>
        </Pressable>
      ) : null}
    </Ctx.Provider>
  );
}
