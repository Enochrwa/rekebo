'use client';

import { CustomerDeposits } from '@/features/deposits/deposits';
import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useRef, useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { PageHeader } from '@/components/ui/page';
import { EmptyState, LoadingState } from '@/components/ui/states';
import { Button } from '@/components/ui/button';
import { useAuthManager, useAuthState } from '@/features/auth/auth-provider';
import { ReviewForm } from '@/features/reviews/review-form';
import { money } from '@/features/quotes/lib';
import { problemRef } from '@/lib/api-errors';
import { apiLang, publicClient } from '@/lib/public-client';
import { CustomerDispute } from '@/features/disputes/customer-dispute';
import { LinkDevice } from '@/features/devices/link-device';
import { GuestGate } from './guest-gate';
import { dateLabel, type Ticket } from './lib';
import { CardLinks, EventList, EvidenceGrid, ProgressBar } from './shop-tickets';

type Who = { kind: 'track'; token: string } | { kind: 'me' };
type Action = 'confirm' | 'cancel' | 'review' | 'dispute';

function WarrantyLine({ w }: { w: Ticket['warranty'] }) {
  const tt = useTranslations('repairs.warranty');
  if (w.state === 'none') return <span>{tt('none')}</span>;
  if (w.state === 'pending') return <span>{tt('pending', { days: w.days })}</span>;
  if (w.state === 'active') return <span className="font-semibold text-teal-800">{tt('active', { date: dateLabel(w.ends_at) })}</span>;
  return <span>{tt('expired', { date: dateLabel(w.ends_at) })}</span>;
}

/** The customer's side of one repair: progress, photos, collection, warranty card and review. */
export function TicketPanel({ requestId, who, enabled }: { requestId: string; who: Who; enabled: boolean }) {
  const tt = useTranslations('repairs');
  const tr = useTranslations();
  const auth = useAuthManager();
  const signedIn = useAuthState().status === 'authenticated';
  const pub = publicClient();
  const qc = useQueryClient();
  const lang = apiLang();
  const guest = useRef<string | null>(null);
  const resume = useRef<(() => void) | null>(null);
  const [pending, setPending] = useState<Action | null>(null);
  const [problem, setProblem] = useState<ReturnType<typeof problemRef> | null>(null);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const key = ['ticket', requestId];
  const useMe = who.kind === 'me' || signedIn;

  const query = useQuery({
    queryKey: key,
    enabled,
    retry: false,
    refetchInterval: 20_000,
    queryFn: async () =>
      who.kind === 'track'
        ? unwrap(await pub.GET('/v1/public/requests/track/{token}/ticket', { params: { path: { token: who.token }, query: { lang } } }))
        : unwrap(await auth.client.GET('/v1/me/requests/{request_id}/ticket', { params: { path: { request_id: requestId }, query: { lang } } })),
  });
  const x = query.data;
  const headers = (): Record<string, string> => (useMe ? {} : { 'X-Guest-Token': guest.current ?? '' });

  const act = useMutation({
    mutationFn: async (a: 'confirm' | 'cancel') => {
      const client = useMe ? auth.client : pub;
      const path = a === 'confirm' ? '/v1/me/tickets/{ticket_id}/confirm-collection' : '/v1/me/tickets/{ticket_id}/cancel';
      return unwrap(await client.POST(path, { params: { path: { ticket_id: x!.id }, header: headers() as never, query: { lang } } }));
    },
    onSuccess: (data) => { qc.setQueryData(key, data); setProblem(null); setPending(null); setConfirmCancel(false); },
    onError: (e) => setProblem(problemRef(e)),
  });

  const need = (a: Action, run: () => void) => {
    setProblem(null);
    if (!useMe && !guest.current) {
      resume.current = run;
      return setPending(a);
    }
    run();
  };
  if (!enabled || !x) return null;
  const failed = problem ?? (act.error ? problemRef(act.error) : null);
  return (
    <section aria-labelledby="repair-h" className="rk-card rk-card-strong space-y-4" data-testid="ticket-panel">
      <h2 id="repair-h" className="rk-section-title">{tt('title')}</h2>
      <div className="space-y-1">
        <p className="text-lg font-semibold">{x.shop.name} · {x.item}</p>
        <p className="text-sm text-gray-600">#{x.public_code} · {money(x.total_amount, x.currency)}</p>
      </div>
      <ProgressBar status={x.status} />
      <p className="rk-section-title" aria-live="polite">{tt(`status.${x.status}`)}{x.overdue ? ` · ${tt('overdue')}` : ''}</p>
      {x.status !== 'collected' && x.status !== 'cancelled' ? <p className="text-sm text-gray-600">{tt('promised', { date: dateLabel(x.promised_ready_at) })}</p> : null}
      {x.status === 'cancelled' && x.cancel_reason ? <p className="text-sm">{tt('cancelledBecause', { reason: tt(`cancelReasons.${x.cancel_reason}`) })}</p> : null}
      <p className="text-sm"><strong>{tt('warranty.title')}:</strong> <WarrantyLine w={x.warranty} /></p>

      {useMe ? <LinkDevice requestId={requestId} /> : null}
      {signedIn ? <CustomerDeposits ticketId={x.id} /> : x.deposit_waiting ? <Alert><Link className="underline" href="/login">{tr('deposits.signIn')}</Link></Alert> : null}

      {x.evidence.length > 0 ? (
        <div className="space-y-2">
          <h3 className="font-semibold">{tt('evidence.customerHint')}</h3>
          <EvidenceGrid evidence={x.evidence} />
        </div>
      ) : null}

      {x.can_confirm_collection ? (
        <div className="space-y-2">
          <p className="text-sm">{tt('collection.help')}</p>
          <Button loading={act.isPending} onClick={() => need('confirm', () => act.mutate('confirm'))}>{tt('collection.confirm')}</Button>
        </div>
      ) : null}
      {x.status === 'collected' ? <p className="text-sm text-teal-800">{x.collection_basis === 'auto' ? tt('collection.auto') : tt('collection.done', { date: dateLabel(x.warranty.starts_at) })}</p> : null}
      {x.can_cancel ? (
        confirmCancel ? (
          <div className="space-y-2">
            <Button variant="danger" loading={act.isPending} onClick={() => need('cancel', () => act.mutate('cancel'))}>{tt('collection.cancel')}</Button>
            <Button variant="ghost" onClick={() => setConfirmCancel(false)}>{tr('common.cancel')}</Button>
          </div>
        ) : (
          <div className="space-y-1">
            <p className="text-xs text-gray-600">{tt('collection.cancelHelp')}</p>
            <Button variant="ghost" onClick={() => setConfirmCancel(true)}>{tt('collection.cancel')}</Button>
          </div>
        )
      ) : null}

      {pending ? <GuestGate prompt={tt('collection.verify')} onVerified={(g) => { guest.current = g; setPending(null); resume.current?.(); resume.current = null; }} /> : null}

      {x.status === 'ready' || x.status === 'collected' ? (
        <CardLinks path={`/v1/me/tickets/${x.id}/warranty-card`} getHeaders={async (): Promise<Record<string, string>> => { if (useMe) { const tok = await auth.getAccessToken(); return tok ? { Authorization: `Bearer ${tok}` } : {}; } return guest.current ? { 'X-Guest-Token': guest.current } : {}; }} />
      ) : null}

      {x.status === 'collected' ? (
        <ReviewForm ticket={x} requestId={requestId} getClient={() => (useMe ? auth.client : pub)} headers={headers} ensureGuest={(run) => need('review', run)} />
      ) : null}

      {x.status !== 'cancelled' ? (
        <CustomerDispute ticketId={x.id} getClient={() => (useMe ? auth.client : pub)} headers={headers} ensureGuest={(run) => need('dispute', run)} />
      ) : null}

      <div className="space-y-2">
        <h3 className="font-semibold">{tt('history')}</h3>
        <EventList events={x.events} viewer="customer" />
      </div>
      {failed ? <Alert kind="error">{tr(failed.key as never)}</Alert> : null}
    </section>
  );
}

/** "My repairs": every ticket of the signed-in customer, newest first. */
export function MyRepairs() {
  const tt = useTranslations('repairs');
  const auth = useAuthManager();
  const list = useInfiniteQuery({
    queryKey: ['me', 'tickets'],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/me/tickets', { params: { query: { lang: apiLang(), ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <main className="rk-page">
      <PageHeader title={tt('mine')} />
      {list.isPending ? <LoadingState label={tt('mine')} /> : null}
      {list.isSuccess && items.length === 0 ? <EmptyState title={tt('empty')} seed="repairs" /> : null}
      <ul className="space-y-2">
        {items.map((r) => (
          <li key={r.id}>
            <Link href={`/me/requests/${r.request_id}`} className="rk-card block space-y-2 rk-card-link">
              <span className="block font-semibold">{r.shop.name} · {r.item}</span>
              <ProgressBar status={r.status} />
              <span className={`block text-sm ${r.status === 'ready' ? 'font-semibold text-teal-800' : 'text-gray-700'}`}>{tt(`status.${r.status}`)}</span>
            </Link>
          </li>
        ))}
      </ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{tt('mine')} +</Button> : null}
    </main>
  );
}
