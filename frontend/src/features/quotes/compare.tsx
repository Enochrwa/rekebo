'use client';

import { unwrap } from '@rekebo/api-client';
import { normaliseOtpCode, normalisePhone } from '@rekebo/validators';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useRef, useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { ShopAvatar } from '@/components/ui/shop-avatar';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { useAuthManager, useAuthState } from '@/features/auth/auth-provider';
import { useOpenChat } from '@/features/conversations/customer-chat';
import { problemRef } from '@/lib/api-errors';
import { apiLang, publicClient } from '@/lib/public-client';
import { Advisor } from '@/features/advisor/advisor';
import { duration, FACTORS, isOpenQuote, money, type CustomerQuote } from './lib';
import { Recommendation } from './recommendation';

type Who = { kind: 'track'; token: string } | { kind: 'me' };

const km = (m: number) => (m / 1000).toFixed(1);

/** The five factors side by side, never folded into one score: the customer weighs them. */
function QuoteCard({ q, onApprove, onDecline, busy, disabled }: { q: CustomerQuote; onApprove: () => void; onDecline: () => void; busy: boolean; disabled: boolean }) {
  const tq = useTranslations('quotes');
  const [open, setOpen] = useState(false);
  const openChat = useOpenChat();
  const d = duration(q.turnaround_hours);
  const approved = q.status === 'approved';
  return (
    <li className={`space-y-3 rk-card ${approved ? 'rk-card-strong' : ''}`} data-testid="quote-card">
      <div className="flex items-start gap-3">
        <ShopAvatar slug={q.shop.business_id} />
        <div className="min-w-0 flex-1">
          <p className="font-semibold">{q.shop.name}</p>
          <p className="text-sm text-gray-600">
            {q.shop.distance_m != null ? `${tq('away', { km: km(q.shop.distance_m) })} · ` : ''}
            {tq('approvedQuotes', { count: q.shop.approved_quotes_12m })}
          </p>
        </div>
      </div>
      <p className="rk-title" aria-label={tq('total')}>{money(q.total_amount, q.currency)}</p>
      {q.badges.length > 0 ? (
        <ul className="flex flex-wrap gap-2" aria-label={tq('factorsHint')}>
          {FACTORS.filter((f) => q.badges.includes(f)).map((f) => (
            <li key={f}><Badge tone="good">{tq(`badges.${f}`)}</Badge></li>
          ))}
        </ul>
      ) : null}
      <dl className="grid grid-cols-2 gap-x-3 gap-y-2 border-y border-gray-200 py-3 text-sm">
        <dt className="text-gray-600">{tq('parts')}</dt>
        <dd>{q.part_quality ? tq(`grades.${q.part_quality.grade}`) : tq('noParts')}</dd>
        <dt className="text-gray-600">{tq('ready')}</dt>
        <dd>{d.unit === 'hours' ? tq('hours', { hours: d.n }) : tq('days', { days: d.n })}</dd>
        <dt className="text-gray-600">{tq('warranty')}</dt>
        <dd>{q.warranty_days === 0 ? tq('noWarranty') : tq('warrantyDays', { days: q.warranty_days })}</dd>
      </dl>
      <button type="button" className="min-h-12 text-sm font-semibold underline" aria-expanded={open} onClick={() => setOpen(!open)}>{tq('lines')}</button>
      {open ? (
        <ul className="space-y-1 text-sm">
          {q.lines.map((l) => (
            <li key={l.id} className="flex justify-between gap-2">
              <span>{l.quantity > 1 ? `${l.quantity} × ` : ''}{l.description}{l.part_grade ? ` (${tq(`grades.${l.part_grade}`)})` : ''}</span>
              <span className="shrink-0">{money(l.amount, q.currency)}</span>
            </li>
          ))}
          {q.note ? <li className="pt-1 text-gray-700">{tq('note')}: {q.note}</li> : null}
        </ul>
      ) : null}
      {openChat ? <Button variant="secondary" onClick={() => openChat(q.shop.business_id)}>{tq('askQuestion')}</Button> : null}
      {approved ? (
        <div className="space-y-1">
          <p className="font-semibold text-teal-800">{tq('approved')}</p>
          <p className="text-sm">{tq('approvedHelp')}</p>
          {q.snapshot ? <p className="break-all text-xs text-gray-500">{tq('proof')}: {q.snapshot.sha256.slice(0, 16)}…</p> : null}
        </div>
      ) : isOpenQuote(q) ? (
        <div className="space-y-2">
          {q.valid_until ? <p className="text-xs text-gray-600">{tq('validUntil', { date: new Date(q.valid_until).toLocaleDateString() })}</p> : null}
          <Button loading={busy} disabled={disabled} onClick={onApprove}>{tq('approve')}</Button>
          <Button variant="ghost" disabled={disabled || busy} onClick={onDecline}>{tq('decline')}</Button>
        </div>
      ) : (
        <p className="text-sm text-gray-600">{tq(`status.${q.status}`)}</p>
      )}
    </li>
  );
}

/** Quotes for one request, for the signed-in owner or for anyone holding the tracking link. */
export function QuoteCompare({ requestId, who, enabled }: { requestId: string; who: Who; enabled: boolean }) {
  const tq = useTranslations('quotes');
  const tr = useTranslations();
  const ta = useTranslations('advisor');
  const [advising, setAdvising] = useState(false);
  const auth = useAuthManager();
  const signedIn = useAuthState().status === 'authenticated';
  const qc = useQueryClient();
  const pub = publicClient();
  const guestToken = useRef<string | null>(null);
  const [verified, setVerified] = useState(false);
  const [pending, setPending] = useState<{ quote: CustomerQuote; action: 'approve' | 'decline' } | null>(null);
  const [phone, setPhone] = useState('');
  const [code, setCode] = useState('');
  const [codeSent, setCodeSent] = useState(false);
  const [problem, setProblem] = useState<ReturnType<typeof problemRef> | null>(null);
  const key = ['quotes', requestId];
  const lang = apiLang();

  const list = useQuery({
    queryKey: key,
    enabled,
    refetchInterval: 20_000,
    queryFn: async () =>
      who.kind === 'track'
        ? unwrap(await pub.GET('/v1/public/requests/track/{token}/quotes', { params: { path: { token: who.token }, query: { lang } } }))
        : unwrap(await auth.client.GET('/v1/me/requests/{request_id}/quotes', { params: { path: { request_id: requestId }, query: { lang } } })),
  });

  const decide = useMutation({
    mutationFn: async (v: { quote: CustomerQuote; action: 'approve' | 'decline'; attempt: string }) => {
      const header = {
        'Idempotency-Key': v.attempt,
        'If-Match': v.quote.etag,
        ...(who.kind === 'me' || signedIn ? {} : { 'X-Guest-Token': guestToken.current ?? '' }),
      };
      const path = v.action === 'approve' ? '/v1/quotes/{quote_id}/approve' : '/v1/quotes/{quote_id}/decline';
      const client = who.kind === 'me' || signedIn ? auth.client : pub;
      return unwrap(await client.POST(path, { params: { path: { quote_id: v.quote.id }, header: header as never, query: { lang } } }));
    },
    onSuccess: (data) => {
      qc.setQueryData(key, data);
      void qc.invalidateQueries({ queryKey: ['track'] });
      void qc.invalidateQueries({ queryKey: ['me', 'request', requestId] });
      setPending(null);
      setProblem(null);
    },
    onError: (e) => {
      setProblem(problemRef(e));
      void qc.invalidateQueries({ queryKey: key });
    },
  });
  // One idempotency key per (quote, action) attempt: a double tap or a retry never decides twice.
  const attempts = useRef(new Map<string, string>());
  const run = (quote: CustomerQuote, action: 'approve' | 'decline') => {
    const k = `${quote.id}:${action}`;
    if (!attempts.current.has(k)) attempts.current.set(k, crypto.randomUUID());
    decide.mutate({ quote, action, attempt: attempts.current.get(k) as string });
  };

  const needsPhone = who.kind === 'track' && !signedIn && !verified;
  const start = (quote: CustomerQuote, action: 'approve' | 'decline') => {
    setProblem(null);
    if (needsPhone) return setPending({ quote, action });
    if (action === 'approve') return setPending({ quote, action });
    run(quote, action);
  };

  async function sendCode() {
    const e164 = normalisePhone(phone);
    if (!e164) return setProblem({ key: 'auth.errors.phoneInvalid' });
    const r = await pub.POST('/v1/guest/otp', { params: { query: { lang } }, body: { phone: e164, channel: 'whatsapp' } });
    if (!r.response.ok && r.response.status !== 429) unwrap(r);
    setCodeSent(true);
  }
  async function verifyAndRun() {
    const e164 = normalisePhone(phone);
    const digits = normaliseOtpCode(code);
    if (!e164 || !digits || !pending) return setProblem({ key: 'auth.errors.codeFormat' });
    try {
      const session = unwrap(await pub.POST('/v1/guest/verify', { body: { phone: e164, code: digits } }));
      guestToken.current = session.guest_token;
      setVerified(true);
      run(pending.quote, pending.action);
    } catch (e) {
      setProblem(problemRef(e));
    }
  }

  const quotes = list.data?.quotes ?? [];
  if (!enabled || (list.isSuccess && quotes.length === 0)) return enabled ? <p className="text-sm text-gray-600">{tq('none')}</p> : null;
  const busy = decide.isPending;
  return (
    <section aria-labelledby="quotes-h" className="space-y-3">
      <h2 id="quotes-h" className="rk-section-title">{tq('compareTitle')}</h2>
      <p className="text-sm text-gray-600">{tq('factorsHint')}</p>
      {list.isError ? <Alert kind="error">{tr('errors.generic')}</Alert> : null}
      {quotes.filter(isOpenQuote).length > 1 && !quotes.some((q) => q.status === 'approved') ? (
        <Recommendation requestId={requestId} {...(who.kind === 'track' ? { token: who.token } : {})} shops={Object.fromEntries(quotes.filter(isOpenQuote).map((q) => [q.id, q.shop.name]))} />
      ) : null}
      <ul className="space-y-3">
        {quotes.map((q) => (
          <QuoteCard key={q.id} q={q} busy={busy && pending?.quote.id === q.id} disabled={busy || (pending !== null && pending.quote.id !== q.id)} onApprove={() => start(q, 'approve')} onDecline={() => start(q, 'decline')} />
        ))}
      </ul>
      {quotes.some(isOpenQuote) ? (
        <details className="rk-panel py-1" onToggle={(e) => setAdvising(e.currentTarget.open)}>
          <summary className="min-h-12 cursor-pointer content-center font-semibold">{ta('open')}</summary>
          {advising ? <div className="pb-3"><Advisor repairCost={Math.min(...quotes.filter(isOpenQuote).map((q) => q.total_amount))} /></div> : null}
        </details>
      ) : null}
      {pending ? (
        <div role="dialog" aria-modal="false" aria-label={tq('approve')} className="rk-card rk-card-strong space-y-3">
          {needsPhone ? (
            <>
              <p className="font-semibold">{tq('verifyTitle')}</p>
              <p className="text-sm">{tq('verifyHelp')}</p>
              <Field label={tq('phone')} type="tel" inputMode="tel" autoComplete="tel" value={phone} onChange={(e) => { setPhone(e.target.value); setCodeSent(false); }} />
              {codeSent ? (
                <>
                  <Field label={tq('code')} inputMode="numeric" autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} />
                  <Button loading={busy} onClick={() => void verifyAndRun()}>{pending.action === 'approve' ? tq('confirmApprove') : tq('decline')}</Button>
                </>
              ) : (
                <Button onClick={() => void sendCode()}>{tq('sendCode')}</Button>
              )}
            </>
          ) : (
            <>
              <p>{tq('approveConfirm', { shop: pending.quote.shop.name, amount: money(pending.quote.total_amount, pending.quote.currency) })}</p>
              <Button loading={busy} onClick={() => run(pending.quote, pending.action)}>{tq('approve')}</Button>
            </>
          )}
          <Button variant="ghost" onClick={() => setPending(null)}>{tr('common.cancel')}</Button>
        </div>
      ) : null}
      {problem ? <Alert kind="error">{tr(problem.key, problem.values)}</Alert> : null}
    </section>
  );
}
