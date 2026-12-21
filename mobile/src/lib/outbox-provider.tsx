import * as SQLite from 'expo-sqlite';
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { AppState } from 'react-native';
import { afterFirstPaint } from './defer';
import { useAuthManager, useAuthState } from '@/auth/auth-provider';
import { onRegainedConnection, isOnline } from './connectivity';
import { useFlags } from './client-config';
import { Outbox, type OutboxItem } from './outbox';
import { buildHandlers } from './outbox-handlers';

interface Ctx {
  /** False until the database is open, or when the server switched the outbox off. */
  ready: boolean;
  items: OutboxItem[];
  /** Waiting or running (given-up items are listed but not counted as "waiting"). */
  waiting: number;
  enqueue(kind: string, payload: Record<string, unknown>, key?: string): Promise<void>;
  retry(id: string): Promise<void>;
  discard(id: string): Promise<void>;
  flush(): Promise<void>;
}

const idle: Ctx = {
  ready: false, items: [], waiting: 0,
  enqueue: () => Promise.resolve(), retry: () => Promise.resolve(), discard: () => Promise.resolve(), flush: () => Promise.resolve(),
};
const OutboxCtx = createContext<Ctx>(idle);
export const useOutbox = (): Ctx => useContext(OutboxCtx);

/** Opens the on-device queue for the signed-in person and replays it at start, on foreground and when the network returns. */
export function OutboxProvider({ children }: { children: ReactNode }) {
  const auth = useAuthManager();
  const signedIn = useAuthState().status === 'authenticated';
  const { outbox: enabled } = useFlags();
  const [items, setItems] = useState<OutboxItem[]>([]);
  const [box, setBox] = useState<Outbox | null>(null);
  const live = useRef(true);

  useEffect(() => {
    live.current = true;
    return () => { live.current = false; };
  }, []);

  useEffect(() => {
    if (!signedIn || !enabled) return;
    let off: (() => void)[] = [];
    let cancelled = false;
    let cancelDefer: () => void = () => undefined;
    void (async () => {
      // Opening the database is not needed to draw the first screen: let it draw first.
      await new Promise<void>((resolve) => { cancelDefer = afterFirstPaint(resolve, 150); });
      if (cancelled) return;
      const db = await SQLite.openDatabaseAsync('rekebo-outbox.db');
      const next = new Outbox({ db, handlers: buildHandlers(auth), online: isOnline });
      await next.init();
      if (cancelled) return;
      const refresh = () => void next.list().then((l) => { if (live.current && !cancelled) setItems(l); });
      off = [
        next.subscribe(refresh),
        onRegainedConnection(() => void next.flush()),
        (() => { const s = AppState.addEventListener('change', (st) => { if (st === 'active') void next.flush(); }); return () => s.remove(); })(),
      ];
      setBox(next);
      refresh();
      void next.flush();
    })();
    return () => { cancelled = true; cancelDefer(); off.forEach((f) => f()); setBox(null); setItems([]); };
  }, [auth, signedIn, enabled]);

  const enqueue = useCallback(async (kind: string, payload: Record<string, unknown>, key?: string) => { await box?.enqueue(kind, payload, key); }, [box]);
  const value = useMemo<Ctx>(
    () => ({
      ready: !!box,
      items,
      waiting: items.filter((i) => i.status !== 'failed').length,
      enqueue,
      retry: async (id) => { await box?.retry(id); },
      discard: async (id) => { await box?.discard(id); },
      flush: async () => { await box?.flush(); },
    }),
    [box, items, enqueue],
  );
  return <OutboxCtx.Provider value={value}>{children}</OutboxCtx.Provider>;
}
