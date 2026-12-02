'use client';

import { createAuthManager, type AuthManager, type AuthState } from '@rekebo/api-client';
import { createContext, useContext, useEffect, useState, useSyncExternalStore, type ReactNode } from 'react';
import { publicApiUrl } from '@/lib/env';

const WEB_VERSION = process.env.NEXT_PUBLIC_APP_VERSION ?? '0.1.0';
const AuthContext = createContext<AuthManager | null>(null);

export function AuthProvider({ children, manager }: { children: ReactNode; manager?: AuthManager }) {
  const [auth] = useState(
    () =>
      manager ??
      createAuthManager({
        mode: 'web',
        baseUrl: publicApiUrl(),
        clientId: `web/${WEB_VERSION}`,
        // <html lang> is set from the resolved locale by the root layout.
        getLocale: () => (typeof document === 'undefined' ? 'rw' : document.documentElement.lang || 'rw'),
      }),
  );

  useEffect(() => {
    // Silent session restore from the httpOnly cookie (no-op when there is none).
    if (auth.getState().status === 'loading') void auth.restore();
  }, [auth]);

  return <AuthContext.Provider value={auth}>{children}</AuthContext.Provider>;
}

export function useAuthManager(): AuthManager {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error('useAuthManager must be used inside <AuthProvider>');
  return auth;
}

export function useAuthState(): AuthState {
  const auth = useAuthManager();
  return useSyncExternalStore(auth.subscribe, auth.getState, auth.getState);
}
