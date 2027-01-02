'use client';

import { useInfiniteQuery, useQuery } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthState } from '@/features/auth/auth-provider';
import { sideKey, type Conversation, type Side } from './api';
import { useConversationApi } from './thread';

const LIST_POLL_MS = 30_000;

/** Unread messages for one side; drives the tab and navigation badges. */
export function useUnreadMessages(side: Side): number {
  const api = useConversationApi(side);
  const signedIn = useAuthState().status === 'authenticated';
  const q = useQuery({
    queryKey: ['chat', sideKey(side), 'unread'],
    enabled: signedIn,
    refetchInterval: LIST_POLL_MS,
    queryFn: () => api.unread(),
  });
  return q.data?.unread ?? 0;
}

function Row({ c, href }: { c: Conversation; href: string }) {
  const t = useTranslations('chat');
  return (
    <li>
      <Link href={href} className={`block space-y-1 rk-card ${c.unread > 0 ? 'rk-card-strong' : ''}`}>
        <span className="flex items-center justify-between gap-2">
          <span className="font-semibold">{c.title} · {c.item}</span>
          {c.unread > 0 ? <span className="shrink-0 rounded-full bg-gold-500 px-2 text-xs font-bold text-gray-900" aria-label={t('unreadN', { count: c.unread })}>{c.unread}</span> : null}
        </span>
        <span className="block truncate text-sm">{c.last_message ?? t('photoOnly')}</span>
        <span className="flex gap-2 text-xs text-gray-600">
          <span>{c.district_name}</span>
          {c.last_message_at ? <time dateTime={c.last_message_at}>{new Date(c.last_message_at).toLocaleDateString()}</time> : null}
          {c.needs_reply && c.can_write ? <span className="font-semibold text-teal-800">{t('needsReply')}</span> : null}
          {c.can_write ? null : <span>{t('isClosed')}</span>}
        </span>
      </Link>
    </li>
  );
}

function ConversationList({ side, base, needsReply }: { side: Side; base: string; needsReply: boolean }) {
  const t = useTranslations('chat');
  const tr = useTranslations();
  const api = useConversationApi(side);
  const list = useInfiniteQuery({
    queryKey: ['chat', sideKey(side), 'list', needsReply],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => api.list({ cursor: pageParam, needsReply }),
    getNextPageParam: (last) => last.next_cursor ?? null,
    refetchInterval: LIST_POLL_MS,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <>
      {list.isError ? <Alert kind="error">{tr('errors.generic')}</Alert> : null}
      {list.isSuccess && items.length === 0 ? <p className="text-gray-600">{needsReply ? t('allAnswered') : t('empty')}</p> : null}
      <ul className="space-y-2">{items.map((c) => <Row key={c.id} c={c} href={`${base}/${c.id}`} />)}</ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{tr('requests.loadMore')}</Button> : null}
    </>
  );
}

export function ShopMessages({ businessId }: { businessId: string }) {
  const t = useTranslations('chat');
  const [needsReply, setNeedsReply] = useState(false);
  return (
    <main className="rk-page">
      <h2 className="rk-section-title">{t('title')}</h2>
      <div className="flex gap-2" role="group" aria-label={t('filter')}>
        {[false, true].map((v) => (
          <button key={String(v)} type="button" aria-pressed={needsReply === v} onClick={() => setNeedsReply(v)} className="rk-choice">{v ? t('needsReply') : t('all')}</button>
        ))}
      </div>
      <ConversationList side={{ kind: 'shop', businessId }} base={`/shop/${businessId}/messages`} needsReply={needsReply} />
    </main>
  );
}

export function MyMessages() {
  const t = useTranslations('chat');
  return (
    <main className="rk-page">
      <h1 className="rk-title">{t('title')}</h1>
      <ConversationList side={{ kind: 'customer' }} base="/me/messages" needsReply={false} />
    </main>
  );
}
