import { createContext, useContext, useEffect, useState, useSyncExternalStore, type ReactNode } from 'react';
import type { AuthManager, AuthState } from '@rekebo/api-client';
import { createMobileAuth } from '@/lib/api';

const Ctx = createContext<AuthManager | null>(null);

export function AuthProvider({ children, manager }: { children: ReactNode; manager?: AuthManager }) {
  const [auth] = useState(() => manager ?? createMobileAuth());
  useEffect(() => {
    if (auth.getState().status === 'loading') void auth.restore();
  }, [auth]);
  return <Ctx.Provider value={auth}>{children}</Ctx.Provider>;
}

export function useAuthManager(): AuthManager {
  const v = useContext(Ctx);
  if (!v) throw new Error('useAuthManager must be used inside <AuthProvider>');
  return v;
}

export function useAuthState(): AuthState {
  const auth = useAuthManager();
  return useSyncExternalStore(auth.subscribe, auth.getState, auth.getState);
}
