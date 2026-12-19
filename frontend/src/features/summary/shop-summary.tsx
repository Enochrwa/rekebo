'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useQuery } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { Alert } from '@/components/ui/alert';
import { useAuthManager } from '@/features/auth/auth-provider';
import { money } from '@/features/quotes/lib';
import { problemRef } from '@/lib/api-errors';
import { apiLang } from '@/lib/public-client';

type Week = components['schemas']['WeekOut'];
type Attribution = components['schemas']['AttributionOut'];

const day = (iso: string) => new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' }).format(new Date(iso));

function Figure({ label, value }: { label: string; value: string | number }) {
  return <div className="rounded-lg bg-gray-50 p-3"><dd className="text-xl font-bold">{value}</dd><dt className="text-xs text-gray-600">{label}</dt></div>;
}

function WeekCard({ w }: { w: Week }) {
  const tt = useTranslations('summary');
  const m = w.metrics;
  return (
    <section className="space-y-3 rounded-lg border border-gray-200 p-3" aria-label={tt('week', { from: day(w.week_start), to: day(w.week_end) })}>
      <h3 className="font-semibold">{tt('week', { from: day(w.week_start), to: day(w.week_end) })}{w.finished ? '' : ` · ${tt('soFar')}`}</h3>
      <dl className="grid grid-cols-2 gap-2">
        <Figure label={tt('customers')} value={m.customers} />
        <Figure label={tt('value')} value={money(m.value_rwf)} />
        <Figure label={tt('requests')} value={m.requests_received} />
        <Figure label={tt('quotes')} value={m.quotes_sent} />
        <Figure label={tt('approved')} value={m.jobs_approved} />
        <Figure label={tt('collected')} value={m.jobs_collected} />
        {m.median_first_quote_minutes !== null ? <Figure label={tt('speed')} value={tt('minutes', { n: m.median_first_quote_minutes })} /> : null}
        {m.rating_average !== null ? <Figure label={tt('rating')} value={`${m.rating_average} ★ (${m.reviews})`} /> : null}
      </dl>
      {m.open_disputes > 0 ? <p className="text-sm font-semibold">{tt('openCases', { n: m.open_disputes })}</p> : null}
    </section>
  );
}

/** The shop's numbers: this week so far, the finished weeks, and which jobs Rekebo brought. */
export function ShopSummary({ businessId }: { businessId: string }) {
  const tt = useTranslations('summary');
  const tr = useTranslations();
  const auth = useAuthManager();
  const sums = useQuery({ queryKey: ['biz', businessId, 'summaries'], queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/summaries', { params: { path: { business_id: businessId }, query: { limit: 8 } } })) });
  const attr = useQuery({ queryKey: ['biz', businessId, 'attribution'], queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/attribution', { params: { path: { business_id: businessId }, query: { lang: apiLang() } } })) as Attribution });
  const err = sums.error ?? attr.error;
  return (
    <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
      <h1 className="text-2xl font-bold">{tt('title')}</h1>
      <p className="text-sm text-gray-600">{tt('hint')}</p>
      {err ? <Alert kind="error">{tr(problemRef(err).key as never)}</Alert> : null}
      {sums.data ? <WeekCard w={sums.data.current} /> : null}
      {attr.data ? (
        <section className="space-y-2" aria-labelledby="attr-h">
          <h2 id="attr-h" className="text-lg font-semibold">{tt('attribution.title')}</h2>
          <p className="text-sm text-gray-600">{tt('attribution.hint')}</p>
          <p className="text-sm"><strong>{attr.data.platform_jobs}</strong> {tt('attribution.platform')} · {money(attr.data.platform_value_rwf)}<br /><strong>{attr.data.shop_owned_jobs}</strong> {tt('attribution.shopOwned')} · {money(attr.data.shop_owned_value_rwf)}</p>
          <ul className="space-y-1">
            {attr.data.jobs.map((j) => (
              <li key={j.ticket_id} className="flex justify-between rounded-lg bg-gray-50 p-2 text-sm">
                <span>#{j.ticket_code} · {j.item} · {day(j.approved_at)}</span>
                <span className="font-medium">{tt(`attribution.${j.attribution === 'platform' ? 'platformTag' : 'shopOwnedTag'}`)}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      <h2 className="text-lg font-semibold">{tt('history')}</h2>
      {sums.isSuccess && sums.data.weeks.length === 0 ? <p className="text-sm text-gray-600">{tt('noHistory')}</p> : null}
      {sums.data?.weeks.map((w) => <WeekCard key={w.id ?? w.week_start} w={w} />)}
    </main>
  );
}
