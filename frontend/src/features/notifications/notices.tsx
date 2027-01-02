'use client';

import { EmptyState } from '@/components/ui/states';
import { unwrap, type components } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { useAuthManager, useAuthState } from '@/features/auth/auth-provider';
import { quoteNoticeHref } from '@/features/quotes/lib';

type Notice = components['schemas']['NotificationOut'];
type Prefs = components['schemas']['PreferencesOut'];
type Channel = NonNullable<Prefs['channel_order']>[number];

const messageHref = (kind: string, p: Notice['params']): string | null => {
  if (kind !== 'message.new') return null;
  const id = String(p['conversation_id']);
  return p['business_id'] ? `/shop/${String(p['business_id'])}/messages/${id}` : `/me/messages/${id}`;
};

const sprint8Href = (kind: string, p: Notice['params']): string | null => {
  if (kind === 'dispute.opened_for_shop' || kind === 'dispute.update_for_shop') return `/shop/${String(p['business_id'])}/disputes/${String(p['dispute_id'])}`;
  if (kind === 'dispute.opened_for_customer' || kind === 'dispute.update_for_customer') return `/me/disputes/${String(p['dispute_id'])}`;
  if (kind === 'shop.weekly_summary') return `/shop/${String(p['business_id'])}/summary`;
  if (kind === 'privacy.export_ready') return '/account/privacy';
  if (kind.startsWith('partorder.')) return `/shop/${String(p['business_id'])}/part-orders`;
  if (kind.startsWith('tradein.shop_')) return `/shop/${String(p['business_id'])}/trade-ins`;
  if (kind.startsWith('tradein.')) return `/me/trade-ins/${String(p['trade_in_id'])}`;
  if (kind.startsWith('listing.')) return `/shop/${String(p['business_id'])}/sell`;
  if (kind.startsWith('partreq.')) return `/shop/${String(p['business_id'])}/part-asks`;
  if (kind.startsWith('supplier.') || kind.startsWith('parts.')) return `/shop/${String(p['business_id'])}/supplier`;
  if (kind.startsWith('commission.')) return `/shop/${String(p['business_id'])}/repairs/${String(p['ticket_id'])}`;
  if (kind.startsWith('hold.shop_')) return `/shop/${String(p['business_id'])}/repairs/${String(p['ticket_id'])}`;
  if (kind.startsWith('hold.')) return `/me/requests/${String(p['request_id'])}`;
  if (kind.startsWith('billing.')) return `/shop/${String(p['business_id'])}/billing`;
  if (kind.startsWith('reminder.')) return `/me/devices/${String(p['device_id'])}`;
  return null;
};

/** Fleet notices go to the shop's copy of a request, or the organisation's. */
const fleetHref = (kind: string, params: Notice['params']): string | null => {
  if (!kind.startsWith('fleet.')) return null;
  if (kind === 'fleet.invited') return '/fleet';
  if (kind.startsWith('fleet.shop_')) return `/shop/${String(params['business_id'])}/fleet/${String(params['request_id'])}`;
  return `/fleet/${String(params['organization_id'])}/requests/${String(params['request_id'])}`;
};

const chekiHref = (kind: string, params: Notice['params']): string | null => {
  if (!kind.startsWith('cheki.')) return null;
  if (kind.startsWith('cheki.inspector_')) return '/cheki/inspector';
  return `/cheki/${String(params['inspection_id'])}`;
};

export const noticeHref = (n: Pick<Notice, 'kind' | 'params'>): string =>
  sprint8Href(n.kind, n.params) ??
  fleetHref(n.kind, n.params) ??
  chekiHref(n.kind, n.params) ??
  messageHref(n.kind, n.params) ??
  (n.kind === 'community.question_for_shop' || n.kind === 'community.story_published_for_shop' ? `/shop/${String(n.params['business_id'])}/community` : null) ??
  (n.kind === 'community.story_request' || n.kind === 'community.answer' ? '/me/community' : null) ??
  (n.kind.startsWith('arrival.') ? `/arrivals/${String(n.params['arrival_id'])}` : null) ??
  quoteNoticeHref(n.kind, n.params) ??
  (n.kind === 'review.created'
    ? `/shop/${String(n.params['business_id'])}/reviews`
    : ['ticket.opened', 'ticket.collected', 'ticket.cancelled_by_customer'].includes(n.kind)
      ? `/shop/${String(n.params['business_id'])}/repairs/${String(n.params['ticket_id'])}`
      : null) ??
  (n.kind === 'request.new'
    ? `/shop/${String(n.params['business_id'])}/requests/${String(n.params['request_id'])}`
    : `/me/requests/${String(n.params['request_id'])}`);

/** Notices carry ISO dates; show them the way the reader writes dates. */
const noticeDate = (value: unknown): string =>
  typeof value === 'string' && value ? new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(value)) : '';

export const toTime = (minutes: number): string =>
  `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`;
export const toMinutes = (time: string): number => {
  const [h = 0, m = 0] = time.split(':').map(Number);
  return h * 60 + m;
};

export function useUnreadCount(): number {
  const auth = useAuthManager();
  const signedIn = useAuthState().status === 'authenticated';
  const q = useQuery({
    queryKey: ['me', 'notifications', 'unread'],
    enabled: signedIn,
    refetchInterval: 60_000,
    queryFn: async () => unwrap(await auth.client.GET('/v1/me/notifications', { params: { query: { limit: 1 } } })),
  });
  return q.data?.unread ?? 0;
}

export function NoticeList() {
  const t = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const list = useInfiniteQuery({
    queryKey: ['me', 'notifications', 'list'],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) =>
      unwrap(await auth.client.GET('/v1/me/notifications', { params: { query: pageParam ? { cursor: pageParam } : {} } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ['me', 'notifications'] });
  const readAll = useMutation({
    mutationFn: async () => { await auth.client.POST('/v1/me/notifications/read-all'); },
    onSuccess: refresh,
  });
  const readOne = useMutation({
    mutationFn: async (id: string) => { await auth.client.POST('/v1/me/notifications/{notification_id}/read', { params: { path: { notification_id: id } } }); },
    onSuccess: refresh,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <section aria-labelledby="notices-h" className="space-y-3">
      <h1 id="notices-h" className="rk-title">{t('notices.title')}</h1>
      {list.isError ? <Alert kind="error">{t('errors.generic')}</Alert> : null}
      {list.isSuccess && items.length === 0 ? <EmptyState title={t('notices.empty')} /> : null}
      {items.some((n) => !n.read) ? <Button variant="ghost" onClick={() => readAll.mutate()}>{t('notices.markAll')}</Button> : null}
      <ul className="space-y-2">
        {items.map((n) => (
          <li key={n.id}>
            <Link href={noticeHref(n)} onClick={() => { if (!n.read) readOne.mutate(n.id); }} className={`rk-card rk-card-link block ${n.read ? '' : 'rk-card-strong font-semibold'}`}>
              {n.read ? null : <span className="sr-only">{t('notices.unread')}: </span>}
              {t(`notices.kinds.${n.kind.replace('.', '_')}${n.kind === 'message.new' ? (n.params['business_id'] ? '_shop' : '_customer') : ''}`, {
                code: String(n.params['code'] ?? ''), customers: String(n.params['customers'] ?? ''), item: String(n.params['item'] ?? ''), district: String(n.params['district'] ?? ''),
                count: Number(n.params['count'] ?? 0), shop: String(n.params['shop'] ?? ''), title: String(n.params['title'] ?? ''), amount: String(n.params['amount'] ?? ''),
                date: noticeDate(n.params['date']), target: Number(n.params['target'] ?? 0),
              })}
            </Link>
          </li>
        ))}
      </ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{t('requests.loadMore')}</Button> : null}
    </section>
  );
}

export function PreferencesPanel() {
  const auth = useAuthManager();
  const prefs = useQuery({
    queryKey: ['me', 'notification-preferences'],
    queryFn: async () => unwrap(await auth.client.GET('/v1/me/notification-preferences')),
  });
  return prefs.data ? <PreferencesForm initial={prefs.data} /> : null;
}

function PreferencesForm({ initial }: { initial: Prefs }) {
  const t = useTranslations();
  const auth = useAuthManager();
  const [value, setValue] = useState(initial);
  const save = useMutation({
    mutationFn: async () => {
      // `topics` is read-only information from the server.
      const body = { ...value, topics: undefined };
      return unwrap(await auth.client.PUT('/v1/me/notification-preferences', { body }));
    },
  });
  const set = (patch: Partial<Prefs>) => { save.reset(); setValue((v) => ({ ...v, ...patch })); };
  const toggle = <T,>(list: T[], item: T, on: boolean): T[] => (on ? [...list.filter((x) => x !== item), item] : list.filter((x) => x !== item));
  const timeClass = 'rk-input';
  return (
    <section aria-labelledby="prefs-h" className="space-y-3">
      <h2 id="prefs-h" className="rk-section-title">{t('notices.prefsTitle')}</h2>
      <p className="text-sm text-gray-600">{t('notices.prefsIntro')}</p>
      {(['whatsapp', 'sms'] as const).map((c) => (
        <Checkbox key={c} label={t(`notices.${c}`)} checked={value.opted_in?.includes(c) ?? false} onChange={(e) => set({ opted_in: toggle(value.opted_in ?? [], c, e.target.checked) })} />
      ))}
      <label className="block space-y-1 text-sm">
        {t('notices.first')}
        <select className="rk-input" value={value.channel_order?.[0] ?? 'whatsapp'} onChange={(e) => { const first = e.target.value as Channel; set({ channel_order: [first, first === 'whatsapp' ? 'sms' : 'whatsapp'] }); }}>
          <option value="whatsapp">{t('notices.whatsapp')}</option>
          <option value="sms">{t('notices.sms')}</option>
        </select>
      </label>
      {value.topics.map((topic) => (
        <Checkbox key={topic} label={t(`notices.topics.${topic}`)} checked={!value.topics_off?.includes(topic)} onChange={(e) => set({ topics_off: toggle(value.topics_off ?? [], topic, !e.target.checked) })} />
      ))}
      <div className="flex gap-3 text-sm">
        <label className="space-y-1">{t('notices.quietFrom')}<br /><input type="time" className={timeClass} value={toTime(value.quiet_start_min ?? 1260)} onChange={(e) => set({ quiet_start_min: toMinutes(e.target.value) })} /></label>
        <label className="space-y-1">{t('notices.quietTo')}<br /><input type="time" className={timeClass} value={toTime(value.quiet_end_min ?? 420)} onChange={(e) => set({ quiet_end_min: toMinutes(e.target.value) })} /></label>
      </div>
      <p className="text-sm text-gray-600">{t('notices.quietHint')}</p>
      {save.isError ? <Alert kind="error">{t('errors.generic')}</Alert> : null}
      {save.isSuccess ? <Alert kind="success">{t('notices.saved')}</Alert> : null}
      <Button loading={save.isPending} onClick={() => save.mutate()}>{t('notices.save')}</Button>
    </section>
  );
}
