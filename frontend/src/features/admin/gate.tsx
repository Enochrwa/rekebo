'use client';

import { unwrap } from '@rekebo/api-client';
import { useQuery } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';

const DAYS = 30;

type Pilot = {
  tickets?: { created?: number; active?: number; with_evidence?: number; median_seconds_to_ready?: number | null };
  evidence_coverage?: number | null;
  reviews?: { reviews?: number; average_rating?: number | null };
  open_reports?: number;
};

export const percent = (v: number | null | undefined): string | null => (v === null || v === undefined ? null : `${Math.round(v * 100)}%`);
export const secondsToMinutes = (s: number | null | undefined): number | null => (s === null || s === undefined ? null : Math.round(s / 60));
export const secondsToHours = (s: number | null | undefined): number | null => (s === null || s === undefined ? null : Math.round((s / 3600) * 10) / 10);

function Tile({ label, value, note, tone }: { label: string; value: string; note?: string; tone?: 'ok' | 'no' }) {
  const colour = tone === 'ok' ? 'text-leaf-700' : tone === 'no' ? 'text-danger' : 'text-gray-700';
  return (
    <li className="flex min-h-24 flex-col justify-between rounded-lg border border-gray-200 bg-white p-3">
      <span className="text-3xl font-bold">{value}</span>
      <span className="text-sm text-gray-800">{label}</span>
      {note ? <span className={`text-xs font-medium ${colour}`}>{note}</span> : null}
    </li>
  );
}

/** The milestone gate, read from platform records: every number here is measured, none estimated. */
export function AdminGate() {
  const t = useTranslations('admin.gate');
  const root = useTranslations();
  const auth = useAuthManager();
  const gate = useQuery({ queryKey: ['admin', 'gate'], retry: false, queryFn: async () => unwrap(await auth.client.GET('/v1/admin/metrics/gate')) });
  const pilot = useQuery({ queryKey: ['admin', 'pilot', DAYS], retry: false, queryFn: async () => unwrap(await auth.client.GET('/v1/admin/metrics/pilot', { params: { query: { days: DAYS } } })) as Pilot });
  const quotes = useQuery({ queryKey: ['admin', 'quote-metrics', DAYS], retry: false, queryFn: async () => unwrap(await auth.client.GET('/v1/admin/metrics/quotes', { params: { query: { days: DAYS } } })) });
  const failed = gate.error ?? pilot.error ?? quotes.error;
  const dash = '—';
  const g = gate.data;
  const p = pilot.data;
  const q = quotes.data;
  const medianMin = g?.quote_response_median_minutes ?? null;
  const status = (met: boolean | undefined, hasData = true) => (!hasData ? t('noData') : met ? t('met') : t('notMet'));
  const tone = (met: boolean | undefined, hasData = true) => (!hasData ? undefined : met ? 'ok' : 'no') as 'ok' | 'no' | undefined;
  const firstQuote = secondsToMinutes(q?.median_first_quote_seconds);
  const p90 = secondsToMinutes(q?.p90_first_quote_seconds);
  const ready = secondsToHours(p?.tickets?.median_seconds_to_ready);
  const loading = gate.isLoading || pilot.isLoading || quotes.isLoading;

  return (
    <main className="space-y-6 p-4 pb-16">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold">{t('title')}</h1>
        <p className="text-gray-700">{t('intro')}</p>
        <p className="text-sm text-gray-600">{t('measured')}</p>
      </header>
      {failed ? <Alert kind="error">{root(problemRef(failed).key)}</Alert> : null}
      {loading ? <p role="status" className="text-gray-600">…</p> : null}

      {g ? (
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-4" aria-label={t('title')}>
          <Tile label={t('shops')} value={String(g.weekly_active_shops)} note={`${status(g.met.weekly_active_shops)} · ${t('target', { target: g.targets.weekly_active_shops ?? 0 })}`} tone={tone(g.met.weekly_active_shops)} />
          <Tile label={t('median')} value={medianMin === null ? dash : t('minutes', { n: medianMin })} note={`${status(g.met.quote_response_median_minutes, medianMin !== null)} · ${t('targetUnder', { target: t('minutes', { n: g.targets.quote_response_median_minutes ?? 0 }) })}`} tone={tone(g.met.quote_response_median_minutes, medianMin !== null)} />
          <Tile label={t('devices')} value={String(g.devices_registered)} note={`${status(g.met.devices_registered)} · ${t('target', { target: g.targets.devices_registered ?? 0 })}`} tone={tone(g.met.devices_registered)} />
          <Tile label={t('events')} value={String(g.service_events)} />
        </ul>
      ) : null}

      {p ? (
        <section aria-labelledby="pilot-h" className="space-y-2">
          <h2 id="pilot-h" className="text-lg font-semibold">{t('pilot', { days: DAYS })}</h2>
          <ul className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Tile label={t('created')} value={String(p.tickets?.created ?? 0)} />
            <Tile label={t('active')} value={String(p.tickets?.active ?? 0)} />
            <Tile label={t('withEvidence')} value={String(p.tickets?.with_evidence ?? 0)} />
            <Tile label={t('coverage')} value={percent(p.evidence_coverage) ?? dash} />
            <Tile label={t('ready')} value={ready === null ? dash : t('hours', { n: ready })} />
            <Tile label={t('reviews')} value={String(p.reviews?.reviews ?? 0)} />
            <Tile label={t('rating')} value={p.reviews?.average_rating == null ? dash : p.reviews.average_rating.toFixed(1)} />
            <Tile label={t('openReports')} value={String(p.open_reports ?? 0)} />
          </ul>
        </section>
      ) : null}

      {q ? (
        <section aria-labelledby="quotes-h" className="space-y-2">
          <h2 id="quotes-h" className="text-lg font-semibold">{t('quotes', { days: DAYS })}</h2>
          <ul className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Tile label={t('matched')} value={String(q.matched_requests)} />
            <Tile label={t('withQuote')} value={String(q.requests_with_quote)} />
            <Tile label={t('sent')} value={String(q.quotes_sent)} />
            <Tile label={t('firstQuote')} value={firstQuote === null ? dash : t('minutes', { n: firstQuote })} />
            <Tile label={t('p90')} value={p90 === null ? dash : t('minutes', { n: p90 })} />
            <Tile label={t('threePlus')} value={String(q.requests_with_three_or_more)} note={percent(q.share_with_three_or_more) ?? undefined} />
            <Tile label={t('acceptance')} value={percent(q.acceptance_rate) ?? dash} />
          </ul>
        </section>
      ) : null}

      <div className="flex flex-wrap gap-2">
        <Link href="/admin/disputes" className="inline-flex min-h-12 items-center rounded-lg border border-gray-300 px-4 font-semibold">{t('disputes')}</Link>
        <Button variant="secondary" onClick={() => { void gate.refetch(); void pilot.refetch(); void quotes.refetch(); }}>{t('refresh')}</Button>
      </div>
    </main>
  );
}
