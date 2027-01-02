'use client';

import { Journey } from '@/components/ui/journey';
import { TicketCommission } from '@/features/commission/shop';
import { ShopTicketDeposits } from '@/features/deposits/deposits';
import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { LoadingState } from '@/components/ui/states';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { MultiPhoto, type Photo } from '@/features/common/multi-photo';
import { money } from '@/features/quotes/lib';
import { problemRef } from '@/lib/api-errors';
import { publicApiUrl } from '@/lib/env';
import { pickVariant } from '@/lib/format';
import { apiLang } from '@/lib/public-client';
import { AssignTechnician } from './assign';
import { ShopTicketDevice } from '@/features/devices/shop-device';
import { ShopOpenDispute } from '@/features/disputes/shop-disputes';
import { CANCEL_REASONS, dateLabel, isFinal, primaryStep, PROGRESS, progress, STAGES, stageFor, type CancelReason, type Stage, type Ticket } from './lib';

type Filter = 'active' | 'ready' | 'done' | 'all';
const FILTERS: Filter[] = ['active', 'ready', 'done', 'all'];

export function ProgressBar({ status }: { status: Ticket['status'] }) {
  const pct = Math.round(progress(status) * 100);
  return (
    <div role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct}>
      <Journey done={status === 'cancelled' ? 0 : Math.round(progress(status) * (PROGRESS.length - 1)) + 1} total={PROGRESS.length} />
    </div>
  );
}

export function ShopRepairs({ businessId }: { businessId: string }) {
  const tt = useTranslations('repairs');
  const auth = useAuthManager();
  const [filter, setFilter] = useState<Filter>('active');
  const list = useInfiniteQuery({
    queryKey: ['biz', businessId, 'tickets', filter],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/businesses/{business_id}/tickets', { params: { path: { business_id: businessId }, query: { filter, lang: apiLang(), ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
    refetchInterval: 30_000,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <main className="rk-page">
      <h2 className="rk-section-title">{tt('title')}</h2>
      <div role="tablist" aria-label={tt('title')} className="flex gap-1 overflow-x-auto">
        {FILTERS.map((f) => (
          <button key={f} role="tab" aria-selected={filter === f} onClick={() => setFilter(f)} className="rk-choice shrink-0">{tt(`filters.${f}`)}</button>
        ))}
      </div>
      {list.isSuccess && items.length === 0 ? <p className="text-[var(--text-muted)]">{tt('emptyShop')}</p> : null}
      <ul className="rk-tickets">
        {items.map((r) => (
          <li key={r.id}>
            <Link href={`/shop/${businessId}/repairs/${r.id}`} className="rk-card rk-card-link flex h-full flex-col gap-3">
              <span className="flex items-start justify-between gap-2">
                <span className="text-lg font-semibold">{r.item}</span>
                <span className="text-sm text-[var(--text-muted)]">#{r.public_code}</span>
              </span>
              <ProgressBar status={r.status} />
              <span className="flex flex-wrap items-center justify-between gap-2 text-sm">
                <span className="rk-pill" data-tone={r.status === 'ready' ? 'ready' : 'open'}>{tt(`status.${r.status}`)}</span>
                {r.overdue ? <span className="rk-pill" data-tone="late">{tt('overdue')}</span> : <span className="text-[var(--text-muted)]">{tt('promised', { date: dateLabel(r.promised_ready_at) })}</span>}
                <span className="ml-auto text-base font-semibold">{money(r.total_amount, r.currency)}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{tt('title')} +</Button> : null}
    </main>
  );
}

export function EventList({ events, viewer }: { events: Ticket['events']; viewer: 'shop' | 'customer' }) {
  const tt = useTranslations('repairs');
  return (
    <ol className="space-y-2 border-l-2 border-[var(--border)] pl-3">
      {[...events].reverse().map((e) => (
        <li key={e.id} className="text-sm">
          <span className="font-medium">{e.kind === 'handover' ? tt('handoverEvent') : e.kind === 'assign' ? tt('assignEvent') : tt(`status.${e.to_status}`)}</span>
          <span className="text-[var(--text-muted)]"> · {e.actor_kind === 'customer' && viewer === 'customer' ? tt('actor.you') : tt(`actor.${e.actor_kind}`)} · {new Date(e.created_at).toLocaleString()}</span>
          {e.note ? <span className="block text-[var(--text-muted)]">{e.note}</span> : null}
        </li>
      ))}
    </ol>
  );
}

export function EvidenceGrid({ evidence, onRemove }: { evidence: Ticket['evidence']; onRemove?: (id: string) => void }) {
  const tt = useTranslations('repairs');
  if (evidence.length === 0) return <p className="text-sm text-[var(--text-muted)]">{tt('evidence.none')}</p>;
  return (
    <ul className="grid grid-cols-3 gap-2">
      {evidence.map((e) => {
        const v = pickVariant(e.variants, ['w480', 'w1600']);
        return (
          <li key={e.id} className="relative space-y-1">
            {v ? <a href={(e.variants['w1600'] ?? v).url} target="_blank" rel="noopener noreferrer"><img src={v.url} alt={e.caption ?? tt(`stages.${e.stage}`)} className="aspect-square w-full rounded-2xl border border-[var(--border)] object-cover" /></a> : <div className="aspect-square rounded-2xl bg-[var(--muted)]" />}
            <span className="block text-xs text-[var(--text-muted)]">{tt(`stages.${e.stage}`)}</span>
            {onRemove ? <button type="button" aria-label={tt('evidence.remove')} onClick={() => onRemove(e.id)} className="absolute -right-1 -top-1 grid size-8 place-items-center rounded-full bg-danger text-white">×</button> : null}
          </li>
        );
      })}
    </ul>
  );
}

export function ShopRepairDetail({ businessId, ticketId }: { businessId: string; ticketId: string }) {
  const tt = useTranslations('repairs');
  const tr = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const lang = apiLang();
  const key = ['biz', businessId, 'ticket', ticketId];
  const ticket = useQuery({
    queryKey: key,
    refetchInterval: 20_000,
    queryFn: async () => {
      const res = await auth.client.GET('/v1/businesses/{business_id}/tickets/{ticket_id}', { params: { path: { business_id: businessId, ticket_id: ticketId }, query: { lang } } });
      return { t: unwrap(res), tag: res.response.headers.get('ETag') ?? '' };
    },
  });
  const [note, setNote] = useState('');
  const [cancelling, setCancelling] = useState(false);
  const [reason, setReason] = useState<CancelReason | ''>('');
  const [stage, setStage] = useState<Stage | null>(null);
  const [photos, setPhotos] = useState<Photo[]>([]);
  const refresh = () => qc.invalidateQueries({ queryKey: ['biz', businessId] });
  const base = { path: { business_id: businessId, ticket_id: ticketId } };

  const move = useMutation({
    mutationFn: async (to: Ticket['status']) => unwrap(await auth.client.POST('/v1/businesses/{business_id}/tickets/{ticket_id}/transition', { params: { ...base, header: { 'If-Match': ticket.data?.tag ?? '' } as never, query: { lang } }, body: { to, note: note.trim() || null, cancel_reason: to === 'cancelled' ? (reason || null) : null } })),
    onSuccess: () => { setNote(''); setCancelling(false); setReason(''); return refresh(); },
    onError: () => refresh(),
  });
  const handover = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/tickets/{ticket_id}/handover', { params: { ...base, header: { 'If-Match': ticket.data?.tag ?? '' } as never, query: { lang } } })),
    onSuccess: refresh,
    onError: () => refresh(),
  });
  const attach = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/tickets/{ticket_id}/evidence', { params: { ...base, query: { lang } }, body: { stage: stage ?? stageFor(ticket.data!.t.status), media_ids: photos.map((p) => p.id), caption: null } })),
    onSuccess: () => { setPhotos([]); return refresh(); },
  });
  const remove = useMutation({
    mutationFn: async (linkId: string) => { await auth.client.DELETE('/v1/businesses/{business_id}/tickets/{ticket_id}/evidence/{link_id}', { params: { path: { ...base.path, link_id: linkId } } }); },
    onSuccess: refresh,
  });

  if (ticket.isError) return <main className="rk-page"><Alert kind="error">{tr('problems.ticket.not_found')}</Alert></main>;
  const x = ticket.data?.t;
  if (!x) return <div className="rk-page"><LoadingState label="…" /></div>;
  const final = isFinal(x.status);
  const steps = x.next_steps ?? [];
  const primary = primaryStep(steps);
  const failed = move.error ?? handover.error ?? attach.error ?? remove.error;
  return (
    <main className="rk-page">
      <header className="space-y-1">
        <Link href={`/shop/${businessId}/repairs`} className="text-sm text-[var(--accent)] underline">{tt('title')}</Link>
        <h2 className="rk-section-title">{x.item}</h2>
        <p className="text-sm text-[var(--text-muted)]">#{x.public_code} · {money(x.total_amount, x.currency)}{x.walk_in ? ` · ${tr('quotes.walkIn.title')}` : ''}</p>
      </header>
      <ProgressBar status={x.status} />
      {x.status === 'cancelled' ? null : (
        <ol className="rk-steps">
          {PROGRESS.map((s, i) => {
            const at = Math.round(progress(x.status) * (PROGRESS.length - 1));
            return <li key={s} data-done={i < at} aria-current={i === at ? 'step' : undefined}>{tt(`status.${s}`)}</li>;
          })}
        </ol>
      )}
      <p className="rk-section-title" aria-live="polite">{tt(`status.${x.status}`)}{x.overdue ? ` · ${tt('overdue')}` : ''}</p>
      {x.status === 'cancelled' && x.cancel_reason ? <p className="text-sm text-[var(--text-muted)]">{tt('cancelledBecause', { reason: tt(`cancelReasons.${x.cancel_reason}`) })}</p> : null}

      {!final ? (
        <section className="space-y-2" aria-label={tt('next')}>
          <label className="block text-sm font-medium" htmlFor="note">{tt('note')}</label>
          <input id="note" value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} className="rk-input" />
          {x.status === 'ready' ? (
            x.handed_over_at ? <Alert kind="info">{tt('handover.waiting')}</Alert> : (
              <>
                <p className="text-sm text-[var(--text-muted)]">{tt('handover.help')}</p>
                <Button loading={handover.isPending} onClick={() => handover.mutate()}>{tt('handover.action')}</Button>
              </>
            )
          ) : primary ? (
            <Button loading={move.isPending} onClick={() => move.mutate(primary as Ticket['status'])}>{tt(`move.${primary}` as never)}</Button>
          ) : null}
          {primary === 'ready' && x.evidence.length === 0 ? <Alert kind="info">{tt('evidence.required')}</Alert> : null}
          {steps.filter((s) => s !== primary && s !== 'cancelled').map((s) => (
            <Button key={s} variant="secondary" loading={move.isPending} onClick={() => move.mutate(s)}>{tt(`move.${s}` as never)}</Button>
          ))}
          {steps.includes('cancelled') ? (
            cancelling ? (
              <div className="space-y-2 rounded-2xl border border-[var(--border)] p-3">
                <p className="font-medium">{tt('cancelReasonTitle')}</p>
                <div role="radiogroup" className="space-y-1">
                  {CANCEL_REASONS.map((r) => (
                    <label key={r} className="flex min-h-12 items-center gap-3"><input type="radio" name="reason" checked={reason === r} onChange={() => setReason(r)} className="size-5" />{tt(`cancelReasons.${r}`)}</label>
                  ))}
                </div>
                <Button variant="danger" disabled={!reason} loading={move.isPending} onClick={() => move.mutate('cancelled')}>{tt('move.cancelled')}</Button>
                <Button variant="ghost" onClick={() => setCancelling(false)}>{tr('common.cancel')}</Button>
              </div>
            ) : <Button variant="ghost" onClick={() => setCancelling(true)}>{tt('move.cancelled')}</Button>
          ) : null}
        </section>
      ) : null}

      {!final ? <AssignTechnician businessId={businessId} ticketId={ticketId} etag={ticket.data?.tag ?? ''} current={x.technician_user_id ?? null} /> : null}
      <ShopTicketDevice businessId={businessId} ticketId={ticketId} />
      {x.status === 'ready' || x.status === 'collected' ? <ShopOpenDispute businessId={businessId} ticketId={ticketId} /> : null}

      <ShopTicketDeposits businessId={businessId} ticketId={ticketId} />
      <TicketCommission businessId={businessId} ticketId={ticketId} />

      <section aria-labelledby="ev-h" className="space-y-3">
        <h3 id="ev-h" className="rk-section-title">{tt('evidence.title')}</h3>
        <EvidenceGrid evidence={x.evidence} {...(final ? {} : { onRemove: (id: string) => remove.mutate(id) })} />
        {!final ? (
          <div className="rk-card space-y-2">
            <label className="block text-sm font-medium" htmlFor="stage">{tt('evidence.stage')}</label>
            <select id="stage" value={stage ?? stageFor(x.status)} onChange={(e) => setStage(e.target.value as Stage)} className="rk-input">
              {STAGES.map((s) => <option key={s} value={s}>{tt(`stages.${s}`)}</option>)}
            </select>
            <MultiPhoto auth={auth} purpose="evidence" value={photos} onChange={setPhotos} max={8} capture label={tt('evidence.add')} hint={tt('evidence.hint')} />
            {photos.length > 0 ? <Button loading={attach.isPending} onClick={() => attach.mutate()}>{tt('evidence.add')}</Button> : null}
          </div>
        ) : null}
      </section>

      {x.status === 'ready' || x.status === 'collected' ? <CardLinks path={`/v1/businesses/${businessId}/tickets/${ticketId}/warranty-card`} getHeaders={async (): Promise<Record<string, string>> => { const tok = await auth.getAccessToken(); return tok ? { Authorization: `Bearer ${tok}` } : {}; }} /> : null}
      {x.review ? (
        <section aria-labelledby="rv-h" className="rk-panel space-y-1">
          <h3 id="rv-h" className="font-semibold">{tr('reviews.title')}</h3>
          <p>{tr('reviews.stars', { n: x.review.rating })}</p>
          {x.review.body ? <p className="whitespace-pre-wrap text-sm">{x.review.body}</p> : null}
          <Link href={`/shop/${businessId}/reviews`} className="underline">{tr('reviews.reply')}</Link>
        </section>
      ) : null}
      <section aria-labelledby="hist-h" className="space-y-2">
        <h3 id="hist-h" className="rk-section-title">{tt('history')}</h3>
        <EventList events={x.events} viewer="shop" />
      </section>
      {failed ? <Alert kind="error">{tr(problemRef(failed).key as never)}</Alert> : null}
    </main>
  );
}

/** Fetches the card with the sign-in header, then offers it as a download (links can't carry auth). */
export function CardLinks({ path, getHeaders }: { path: string; getHeaders: () => Promise<Record<string, string>> }) {
  const tt = useTranslations('repairs');
  const [error, setError] = useState(false);
  async function open(format: 'png' | 'pdf') {
    setError(false);
    try {
      const res = await fetch(`${publicApiUrl()}${path}?format=${format}&lang=${apiLang()}`, { headers: await getHeaders() });
      if (!res.ok) throw new Error(String(res.status));
      const url = URL.createObjectURL(await res.blob());
      window.open(url, '_blank', 'noopener');
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch {
      setError(true);
    }
  }
  return (
    <section aria-labelledby="card-h" className="space-y-2">
      <h3 id="card-h" className="rk-section-title">{tt('card.title')}</h3>
      <p className="text-sm text-[var(--text-muted)]">{tt('card.note')}</p>
      <div className="grid grid-cols-2 gap-2">
        <Button variant="secondary" onClick={() => void open('png')}>{tt('card.png')}</Button>
        <Button variant="secondary" onClick={() => void open('pdf')}>{tt('card.pdf')}</Button>
      </div>
      {error ? <Alert kind="error">{tt('card.failed')}</Alert> : null}
    </section>
  );
}
