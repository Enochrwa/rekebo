'use client';

import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import Link from 'next/link';
import { useLocale, useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { useAuthManager } from '@/features/auth/auth-provider';
import { field, fieldLabel, type T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';
import { money } from '@/features/quotes/lib';
import { canWrite, card, day, deviceName, useIntentKey, type GroupRequest, type Organisation } from './common';

export function Requests({ org }: { org: Organisation }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const list = useInfiniteQuery({
    queryKey: ['fleet', org.id, 'requests', lang],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/organizations/{organization_id}/requests', { params: { path: { organization_id: org.id }, query: { lang, ...(pageParam ? { before: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <section className="space-y-3">
      <Problem error={list.error} />
      {list.isSuccess && items.length === 0 ? <p className="text-sm">{t('fleet.requests.none')}</p> : null}
      <ul className="space-y-2">
        {items.map((r) => (
          <li key={r.id}>
            <Link href={`/fleet/${org.id}/requests/${r.id}`} className="block rounded-lg border border-gray-200 p-3">
              <span className="font-semibold">{r.title}</span>
              <span className="block text-sm text-gray-600">{t(`fleet.requests.status.${r.status}`)} · {t('fleet.requests.devices', { count: r.lines.length })} · {t('fleet.requests.quoteCount', { count: r.quotes.length })}</span>
            </Link>
          </li>
        ))}
      </ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{t('fleet.devices.more')}</Button> : null}
      {canWrite(org) ? <NewRequest org={org} /> : null}
    </section>
  );
}

function NewRequest({ org }: { org: Organisation }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const qc = useQueryClient();
  const keyFor = useIntentKey();
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState('');
  const [note, setNote] = useState('');
  const [picked, setPicked] = useState<Record<string, string>>({});
  const [names, setNames] = useState<Record<string, string>>({});
  const [search, setSearch] = useState('');
  const devices = useQuery({
    queryKey: ['fleet', org.id, 'devices', 'choose', search, lang],
    enabled: open,
    queryFn: async () => unwrap(await auth.client.GET('/v1/organizations/{organization_id}/devices', { params: { path: { organization_id: org.id }, query: { lang, status: 'active', limit: 100, ...(search.trim() ? { q: search.trim() } : {}) } } })),
  });
  const lines = Object.entries(picked).map(([device_id, problem]) => ({ device_id, problem }));
  const ready = title.trim().length >= 3 && lines.length > 0 && lines.every((l) => l.problem.trim().length >= 3);
  const send = useMutation({
    mutationFn: async () => {
      const body = { title, note, lines };
      return unwrap(await auth.client.POST('/v1/organizations/{organization_id}/requests', { params: { path: { organization_id: org.id }, header: { 'Idempotency-Key': keyFor(body) }, query: { lang } }, body }));
    },
    onSuccess: () => { keyFor.done(); setPicked({}); setNames({}); setTitle(''); setNote(''); void qc.invalidateQueries({ queryKey: ['fleet', org.id] }); },
  });
  const full = lines.length >= org.max_devices_per_request;
  const found = (devices.data?.items ?? []).filter((d) => !d.in_request).map((d) => ({ id: d.id, name: `${d.asset_tag ? `${d.asset_tag} · ` : ''}${deviceName(d)}` }));
  const choices = [...Object.keys(picked).filter((id) => !found.some((d) => d.id === id)).map((id) => ({ id, name: names[id] ?? '' })), ...found];
  return (
    <details onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary className="min-h-12 py-3 font-semibold text-teal-700">{t('fleet.requests.new')}</summary>
      <form className="space-y-3" onSubmit={(e: FormEvent) => { e.preventDefault(); send.mutate(); }}>
        <p className="text-sm text-gray-600">{t('fleet.requests.privacy')}</p>
        {org.verified ? null : <p className="text-sm text-gray-600">{t('fleet.unverifiedHint', { devices: org.device_limit, lines: org.max_devices_per_request })}</p>}
        <label className={fieldLabel}>{t('fleet.requests.title')}<input className={field} required minLength={3} maxLength={80} value={title} onChange={(e) => setTitle(e.target.value)} /></label>
        <label className={fieldLabel}>{t('fleet.requests.note')}<textarea className={`${field} py-2`} rows={2} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} /></label>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">{t('fleet.requests.pick')}</legend>
          <Problem error={devices.error} />
          <label className={fieldLabel}>{t('fleet.requests.search')}<input className={field} type="search" maxLength={60} value={search} onChange={(e) => setSearch(e.target.value)} /></label>
          {choices.map((d) => (
            <div key={d.id} className={card}>
              <Checkbox
                label={d.name}
                checked={d.id in picked}
                disabled={full && !(d.id in picked)}
                onChange={(e) => { setNames((n) => ({ ...n, [d.id]: d.name })); setPicked((now) => {
                  const next = { ...now };
                  if (e.target.checked) next[d.id] = '';
                  else delete next[d.id];
                  return next;
                }); }}
              />
              {d.id in picked ? <label className={fieldLabel}>{t('fleet.requests.problem')}<input className={field} required minLength={3} maxLength={300} value={picked[d.id]} onChange={(e) => setPicked({ ...picked, [d.id]: e.target.value })} /></label> : null}
            </div>
          ))}
        </fieldset>
        <Problem error={send.error} />
        {send.isSuccess ? <Link className="block py-3 underline" href={`/fleet/${org.id}/requests/${send.data.id}`}>{send.data.title}</Link> : null}
        <Button type="submit" loading={send.isPending} disabled={!ready}>{t('fleet.requests.send')}</Button>
      </form>
    </details>
  );
}

export function RequestDetail({ org, requestId }: { org: Organisation; requestId: string }) {
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const qc = useQueryClient();
  const key = ['fleet', org.id, 'request', requestId, lang];
  const q = useQuery({ queryKey: key, queryFn: async () => unwrap(await auth.client.GET('/v1/organizations/{organization_id}/requests/{request_id}', { params: { path: { organization_id: org.id, request_id: requestId }, query: { lang } } })) });
  const act = useMutation({ mutationFn: async (run: () => Promise<unknown>) => run(), onSettled: () => void qc.invalidateQueries({ queryKey: ['fleet', org.id] }) });
  const path = { organization_id: org.id, request_id: requestId };
  return (
    <section className="space-y-3">
      <Problem error={q.error ?? act.error} />
      {q.data ? (
        <RequestBody
          request={q.data}
          write={canWrite(org)}
          pending={act.isPending}
          onAward={(quoteId) => act.mutate(async () => unwrap(await auth.client.POST('/v1/organizations/{organization_id}/requests/{request_id}/quotes/{quote_id}/award', { params: { path: { ...path, quote_id: quoteId }, query: { lang } } })))}
          onConfirm={(lineId, agree) => act.mutate(async () => unwrap(await auth.client.POST('/v1/organizations/{organization_id}/requests/{request_id}/confirm', { params: { path, query: { lang } }, body: { line_ids: [lineId], agree } })))}
          onCancel={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/organizations/{organization_id}/requests/{request_id}/cancel', { params: { path, query: { lang } } })))}
        />
      ) : null}
    </section>
  );
}

export function RequestBody({ request: r, write, pending, onAward, onConfirm, onCancel }: { request: GroupRequest; write: boolean; pending: boolean; onAward: (quoteId: string) => void; onConfirm: (lineId: string, agree: boolean) => void; onCancel: () => void }) {
  const t = useTranslations() as unknown as T;
  const chosen = r.quotes.find((x) => x.id === r.accepted_quote_id);
  const started = r.lines.some((l) => l.done_at);
  const stoppable = r.status === 'open' || (r.status === 'awarded' && r.lines.some((l) => l.status === 'pending'));
  return (
    <>
      <h2 className="text-xl font-bold">{r.title}</h2>
      <p className="text-sm">{t(`fleet.requests.status.${r.status}`)}{r.status === 'open' ? ` · ${t('fleet.requests.until', { date: day(r.expires_at) })}` : ''}</p>
      {r.note ? <p className="text-sm">{r.note}</p> : null}
      {chosen?.shop?.contact_phone ? <Alert kind="info">{t('fleet.requests.contact', { name: chosen.shop.name, phone: chosen.shop.contact_phone })}</Alert> : null}
      {write && r.lines.some((l) => l.status === 'done') ? <p className="text-sm text-gray-600">{t('fleet.requests.confirmHint')}</p> : null}
      <ul className="space-y-2">
        {r.lines.map((l) => {
          const amount = chosen?.lines.find((x) => x.line_id === l.id)?.amount;
          return (
            <li key={l.id} className={card}>
              <p className="font-medium">{deviceName(l)}</p>
              <p className="text-sm">{l.problem}</p>
              <p className="text-sm text-gray-600">{t(`fleet.requests.lineStatus.${l.status}`)}{amount ? ` · ${money(amount, 'RWF')}` : ''}</p>
              {l.shop_note ? <p className="text-sm">{l.shop_note}</p> : null}
              {write && l.status === 'done' ? (
                <>
                  <Button loading={pending} onClick={() => onConfirm(l.id, true)}>{t('fleet.requests.confirmWork')}</Button>
                  <Button variant="ghost" onClick={() => onConfirm(l.id, false)}>{t('fleet.requests.notDone')}</Button>
                </>
              ) : null}
            </li>
          );
        })}
      </ul>
      <h3 className="font-semibold">{t('fleet.requests.quotes')}</h3>
      {r.quotes.length === 0 ? <p className="text-sm">{t('fleet.requests.noQuotes')}</p> : null}
      {write && r.status === 'open' && r.quotes.length ? <p className="text-sm text-gray-600">{t('fleet.requests.chooseHint')}</p> : null}
      <ul className="space-y-2">
        {r.quotes.map((quote) => (
          <li key={quote.id} className={card}>
            <p className="font-semibold">{quote.shop ? <Link className="underline" href={`/${quote.shop.slug}`}>{quote.shop.name}</Link> : null} · {money(quote.total, quote.currency)}</p>
            <p className="text-sm text-gray-600">{t('fleet.requests.quoteMeta', { priced: quote.priced_devices, days: quote.days, warranty: quote.warranty_days })}</p>
            {quote.note ? <p className="text-sm">{quote.note}</p> : null}
            <details>
              <summary className="min-h-12 py-3 text-sm underline">{t('fleet.requests.devices', { count: r.lines.length })}</summary>
              <ul className="text-sm">
                {r.lines.map((l) => {
                  const amount = quote.lines.find((x) => x.line_id === l.id)?.amount;
                  return <li key={l.id} className="flex justify-between gap-2"><span>{deviceName(l)}: {l.problem}</span><span>{amount ? money(amount, quote.currency) : t('fleet.requests.notPriced')}</span></li>;
                })}
              </ul>
            </details>
            {write && r.status === 'open' && quote.status === 'offered' && quote.shop ? <Button loading={pending} onClick={() => onAward(quote.id)}>{t('fleet.requests.choose')}</Button> : null}
          </li>
        ))}
      </ul>
      {write && stoppable ? <Button variant="danger" onClick={onCancel}>{t(started ? 'fleet.requests.stop' : 'fleet.requests.cancel')}</Button> : null}
    </>
  );
}
