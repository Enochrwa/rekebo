'use client';

import { ApiError, unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useRouter } from 'next/navigation';
import { useEffect, useRef, useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { useAuthManager } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';
import { apiLang } from '@/lib/public-client';
import { draftProblem, emptyQuote, fromShopQuote, GRADES, KINDS, lineTotal, MAX_LINES, money, newLine, quoteTotal, toBody, type LineDraft, type LineKind, type PartGrade, type QuoteDraft } from './lib';

const select = 'min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3';

/** The lines, warranty, time and validity of one quote. Shared by the builder and the walk-in form. */
export function QuoteFields({ value, onChange, suggestions }: { value: QuoteDraft; onChange: (v: QuoteDraft) => void; suggestions?: { catalog_item_id: string; kind: LineKind; description: string; unit_amount: number | null | undefined }[] }) {
  const tq = useTranslations('quotes');
  const setLine = (key: string, patch: Partial<LineDraft>) => onChange({ ...value, lines: value.lines.map((l) => (l.key === key ? { ...l, ...patch } : l)) });
  return (
    <div className="space-y-4">
      {suggestions && suggestions.length > 0 ? (
        <section aria-label={tq('builder.suggestions')} className="space-y-2">
          <h3 className="text-sm font-semibold">{tq('builder.suggestions')}</h3>
          <ul className="flex flex-wrap gap-2">
            {suggestions.map((s) => (
              <li key={s.catalog_item_id}>
                <button type="button" disabled={value.lines.length >= MAX_LINES} className="min-h-12 rounded-lg border border-gray-300 px-3 text-sm" onClick={() => onChange({ ...value, lines: [...value.lines.filter((l) => l.description || l.unit), { ...newLine(s.kind), description: s.description, unit: s.unit_amount != null ? String(s.unit_amount) : '', catalogItemId: s.catalog_item_id }] })}>
                  + {s.description}
                </button>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      <ul className="space-y-3">
        {value.lines.map((l) => (
          <li key={l.key} className="space-y-2 rounded-lg border border-gray-200 p-3" data-testid="quote-line">
            <label className="block space-y-1 text-sm">
              {tq('builder.kind')}
              <select className={select} value={l.kind} onChange={(e) => setLine(l.key, { kind: e.target.value as LineKind, grade: e.target.value === 'part' ? l.grade : '' })}>
                {KINDS.map((k) => <option key={k} value={k}>{tq(`kinds.${k}`)}</option>)}
              </select>
            </label>
            <Field label={tq('builder.description')} maxLength={120} value={l.description} onChange={(e) => setLine(l.key, { description: e.target.value })} />
            {l.kind === 'part' ? (
              <label className="block space-y-1 text-sm">
                {tq('builder.grade')}
                <select className={select} value={l.grade} onChange={(e) => setLine(l.key, { grade: e.target.value as PartGrade })}>
                  <option value="">—</option>
                  {GRADES.map((g) => <option key={g} value={g}>{tq(`grades.${g}`)}</option>)}
                </select>
                <span className="block text-xs text-gray-600">{tq('gradeHint')}</span>
              </label>
            ) : null}
            <div className="grid grid-cols-2 gap-3">
              <Field label={tq('builder.qty')} inputMode="numeric" value={l.quantity} onChange={(e) => setLine(l.key, { quantity: e.target.value.replace(/\D/g, '') })} />
              <Field label={tq('builder.unit')} inputMode="numeric" value={l.unit} onChange={(e) => setLine(l.key, { unit: e.target.value.replace(/\D/g, '') })} />
            </div>
            <div className="flex items-center justify-between text-sm">
              <span>{tq('builder.lineTotal')}: <strong>{money(lineTotal(l))}</strong></span>
              {value.lines.length > 1 ? <button type="button" className="min-h-12 underline" onClick={() => onChange({ ...value, lines: value.lines.filter((x) => x.key !== l.key) })}>{tq('builder.remove')}</button> : null}
            </div>
          </li>
        ))}
      </ul>
      {value.lines.length < MAX_LINES ? <Button variant="secondary" onClick={() => onChange({ ...value, lines: [...value.lines, newLine('part')] })}>{tq('builder.addLine')}</Button> : null}
      <div className="grid grid-cols-2 gap-3">
        <Field label={tq('builder.warranty')} inputMode="numeric" value={value.warranty} onChange={(e) => onChange({ ...value, warranty: e.target.value.replace(/\D/g, '') })} />
        <Field label={tq('builder.turnaround')} inputMode="numeric" value={value.hours} onChange={(e) => onChange({ ...value, hours: e.target.value.replace(/\D/g, '') })} />
      </div>
      <Field label={tq('builder.validDays')} inputMode="numeric" value={value.validDays} onChange={(e) => onChange({ ...value, validDays: e.target.value.replace(/\D/g, '') })} />
      <label className="block space-y-1 text-sm">
        {tq('builder.note')}
        <textarea className="min-h-24 w-full rounded-lg border border-gray-300 p-3" maxLength={400} value={value.note} onChange={(e) => onChange({ ...value, note: e.target.value })} />
      </label>
      <p className="text-lg font-bold" aria-live="polite">{tq('total')}: {money(quoteTotal(value))}</p>
    </div>
  );
}

/** Build, save and send the quote for one request. Edits carry the ETag, so two phones cannot overwrite each other. */
export function QuoteBuilder({ businessId, requestId }: { businessId: string; requestId: string }) {
  const t = useTranslations();
  const tq = useTranslations('quotes');
  const auth = useAuthManager();
  const qc = useQueryClient();
  const router = useRouter();
  const lang = apiLang();
  const [draft, setDraft] = useState<QuoteDraft>(emptyQuote);
  const [quoteId, setQuoteId] = useState<string | null>(null);
  const etag = useRef<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [message, setMessage] = useState<ReturnType<typeof problemRef> | null>(null);
  const [stale, setStale] = useState(false);
  const createKey = useRef(crypto.randomUUID());
  const sendKey = useRef(crypto.randomUUID());
  const base = { path: { business_id: businessId } };

  const request = useQuery({
    queryKey: ['biz', businessId, 'request', requestId],
    queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/requests/{request_id}', { params: { path: { business_id: businessId, request_id: requestId }, query: { lang } } })),
  });
  const suggestions = useQuery({
    queryKey: ['biz', businessId, 'quote-suggestions', requestId],
    queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/requests/{request_id}/quote-suggestions', { params: { path: { business_id: businessId, request_id: requestId } } })),
  });
  // Resume the draft or live quote this shop already has for the request.
  const existing = useQuery({
    queryKey: ['biz', businessId, 'quotes', 'for', requestId],
    queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/quotes', { params: { path: { business_id: businessId }, query: { request_id: requestId, status: 'draft', lang } } })),
  });
  useEffect(() => {
    const first = existing.data?.items[0];
    if (!first || quoteId) return;
    void (async () => {
      const res = await auth.client.GET('/v1/businesses/{business_id}/quotes/{quote_id}', { params: { path: { business_id: businessId, quote_id: first.id }, query: { lang } } });
      const q = unwrap(res);
      etag.current = res.response.headers.get('ETag');
      setQuoteId(q.id);
      setDraft(fromShopQuote(q));
    })();
  }, [existing.data, quoteId, auth.client, businessId, lang]);

  const fail = (e: unknown) => {
    if (e instanceof ApiError && (e.status === 412 || e.status === 428)) setStale(true);
    setMessage(problemRef(e));
  };

  const save = useMutation({
    mutationFn: async () => {
      const body = toBody(draft);
      if (!quoteId) {
        const res = await auth.client.POST('/v1/businesses/{business_id}/quotes', { params: { ...base, header: { 'Idempotency-Key': createKey.current }, query: { lang } }, body: { ...body, request_id: requestId } });
        return { q: unwrap(res), tag: res.response.headers.get('ETag') };
      }
      const res = await auth.client.PUT('/v1/businesses/{business_id}/quotes/{quote_id}', { params: { path: { business_id: businessId, quote_id: quoteId }, header: { 'If-Match': etag.current ?? '' }, query: { lang } }, body });
      return { q: unwrap(res), tag: res.response.headers.get('ETag') };
    },
    onSuccess: ({ q, tag }) => { setQuoteId(q.id); etag.current = tag; setSaved(true); setMessage(null); },
    onError: fail,
  });
  const send = useMutation({
    mutationFn: async () => {
      const { q, tag } = await save.mutateAsync();
      const res = await auth.client.POST('/v1/businesses/{business_id}/quotes/{quote_id}/send', { params: { path: { business_id: businessId, quote_id: q.id }, header: { 'Idempotency-Key': sendKey.current, 'If-Match': tag ?? '' }, query: { lang } } });
      return unwrap(res);
    },
    onSuccess: async (q) => {
      await qc.invalidateQueries({ queryKey: ['biz', businessId] });
      router.push(`/shop/${businessId}/quotes/${q.id}`);
    },
    onError: fail,
  });

  const problem = draftProblem(draft);
  const r = request.data;
  return (
    <main className="space-y-4 p-6 pb-16">
      <h2 className="text-xl font-semibold">{tq('builder.title', { item: r?.category_name ?? '…' })}</h2>
      {r ? <p className="text-sm text-gray-600">{r.district_name}{r.fault_code ? ` · ${t(`requests.faults.${r.fault_code}`)}` : ''}</p> : null}
      {r ? <p className="whitespace-pre-wrap rounded-lg bg-gray-50 p-3 text-sm">{r.description}</p> : null}
      <QuoteFields value={draft} onChange={(v) => { setDraft(v); setSaved(false); }} suggestions={suggestions.data} />
      {problem ? <p className="text-sm text-gray-600">{tq(`builder.${problem}`)}</p> : null}
      {saved ? <Alert kind="success">{tq('builder.saved')}</Alert> : null}
      {stale ? <Alert kind="error">{tq('builder.stale')} <button type="button" className="underline" onClick={() => window.location.reload()}>{tq('builder.reload')}</button></Alert> : null}
      {message && !stale ? <Alert kind="error">{t(message.key, message.values)}</Alert> : null}
      <Button variant="secondary" loading={save.isPending} disabled={problem !== null || send.isPending} onClick={() => save.mutate()}>{tq('builder.saveDraft')}</Button>
      {confirming ? (
        <div className="space-y-2 rounded-lg border border-teal-600 p-3">
          <p>{tq('builder.sendConfirm', { amount: money(quoteTotal(draft)) })}</p>
          <Button loading={send.isPending} onClick={() => send.mutate()}>{tq('builder.send')}</Button>
          <Button variant="ghost" onClick={() => setConfirming(false)}>{t('common.cancel')}</Button>
        </div>
      ) : (
        <Button disabled={problem !== null} onClick={() => setConfirming(true)}>{tq('builder.send')}</Button>
      )}
    </main>
  );
}
