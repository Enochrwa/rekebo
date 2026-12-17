'use client';

import { useMutation } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthState } from '@/features/auth/auth-provider';
import { GuestGate } from '@/features/tickets/guest-gate';
import { problemRef } from '@/lib/api-errors';
import type { Side } from './api';
import { Thread, useConversationApi } from './thread';

const OpenChat = createContext<((businessId: string) => void) | null>(null);
/** Lets a shop row or a quote card start the conversation with that shop. Null outside a request page. */
export const useOpenChat = () => useContext(OpenChat);

function ChatPanel({ side, requestId, businessId, onClose }: { side: Side; requestId: string; businessId: string; onClose: () => void }) {
  const t = useTranslations('chat');
  const tr = useTranslations();
  const api = useConversationApi(side);
  const open = useMutation({ mutationFn: () => api.open({ requestId, businessId }) });
  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    open.mutate();
  }, [open]);
  const failed = open.isError ? problemRef(open.error) : null;
  return (
    <section className="space-y-3 rounded-lg border border-teal-600 p-3" data-testid="chat-panel">
      {failed ? <Alert kind="error">{tr(failed.key, failed.values)}</Alert> : null}
      {open.data ? <Thread side={side} conversationId={open.data.id} /> : failed ? null : <div role="status" aria-busy="true" className="text-gray-600">…</div>}
      <Button variant="secondary" onClick={onClose}>{t('close')}</Button>
    </section>
  );
}

/**
 * The customer's chat on a request page. Signed-in people talk straight away; someone holding only
 * the tracking link proves the phone first (the link alone never reads or writes messages).
 */
export function CustomerChat({ requestId, linkOnly, initialBusinessId, children }: { requestId: string; linkOnly: boolean; initialBusinessId?: string | null; children: ReactNode }) {
  const t = useTranslations('chat');
  const signedIn = useAuthState().status === 'authenticated';
  const [businessId, setBusinessId] = useState<string | null>(initialBusinessId ?? null);
  const [guestToken, setGuestToken] = useState<string | null>(null);
  const panel = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (businessId) panel.current?.scrollIntoView?.({ block: 'start', behavior: 'smooth' });
  }, [businessId]);
  const side: Side | null = !linkOnly || signedIn ? { kind: 'customer' } : guestToken ? { kind: 'guest', token: guestToken } : null;
  return (
    <OpenChat.Provider value={setBusinessId}>
      <div ref={panel}>
        {businessId ? (
          side ? (
            <ChatPanel key={businessId} side={side} requestId={requestId} businessId={businessId} onClose={() => setBusinessId(null)} />
          ) : (
            <div className="space-y-2">
              <GuestGate prompt={t('verifyToChat')} onVerified={setGuestToken} />
              <Button variant="ghost" onClick={() => setBusinessId(null)}>{t('close')}</Button>
            </div>
          )
        ) : null}
      </div>
      {children}
    </OpenChat.Provider>
  );
}
