'use client';

import { ImpactCard } from '@/features/care/care';
import { unwrap } from '@rekebo/api-client';
import { useQuery } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { useAuthManager } from '@/features/auth/auth-provider';
import { money } from '@/features/quotes/lib';
import { apiLang } from '@/lib/public-client';

function Tile({ label, value, href, warn }: { label: string; value: number; href: string; warn?: boolean }) {
  return (
    <Link href={href} className="rk-stat" data-tone={value === 0 ? 'calm' : warn ? 'late' : 'busy'}>
      <b>{value}</b>
      <span>{label}</span>
    </Link>
  );
}

/** Today at a glance (S6-06): what needs the owner now, then plain counts for the last weeks. */
export function ShopHome({ businessId, manager }: { businessId: string; manager: boolean }) {
  const tt = useTranslations('shopHome');
  const auth = useAuthManager();
  const home = useQuery({
    queryKey: ['biz', businessId, 'dashboard'],
    refetchInterval: 30_000,
    queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/dashboard', { params: { path: { business_id: businessId } } })),
  });
  const h = home.data;
  if (!h) return null;
  const base = `/shop/${businessId}`;
  return (
    <section aria-labelledby="today-h" className="space-y-3">
      <h2 id="today-h" className="rk-section-title">{tt('title')}</h2>
      <div className="rk-stats">
        <Tile label={tt('unreadMessages')} value={h.unread_messages} href={`${base}/messages`} />
        <Tile label={tt('newRequests')} value={h.new_requests} href={`${base}/requests`} />
        <Tile label={tt('quotesWaiting')} value={h.quotes_waiting} href={`${base}/quotes`} />
        <Tile label={tt('activeRepairs')} value={h.active_repairs} href={`${base}/repairs`} />
        <Tile label={tt('ready')} value={h.ready_for_collection} href={`${base}/repairs`} />
        <Tile label={tt('overdue')} value={h.overdue} href={`${base}/repairs`} warn />
        <Tile label={tt('awaiting')} value={h.awaiting_confirmation} href={`${base}/repairs`} />
        <Tile label={tt('unanswered')} value={h.unanswered_reviews} href={`${base}/reviews`} />
      </div>
      {manager ? <Insights businessId={businessId} /> : null}
      <ImpactCard businessId={businessId} />
    </section>
  );
}

function Insights({ businessId }: { businessId: string }) {
  const tt = useTranslations('shopHome.insights');
  const auth = useAuthManager();
  const [days, setDays] = useState(30);
  const q = useQuery({
    queryKey: ['biz', businessId, 'insights', days],
    queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/insights', { params: { path: { business_id: businessId }, query: { days, lang: apiLang() } } })),
  });
  const s = q.data;
  const pct = (v: number | null | undefined) => (v == null ? '–' : `${Math.round(v * 100)}%`);
  return (
    <div className="space-y-3 pt-4">
      <h3 className="rk-section-title">{tt('title', { days })}</h3>
      <div role="group" aria-label={tt('title', { days })} className="flex gap-1">
        {[7, 30, 90].map((d) => (
          <button key={d} type="button" aria-pressed={days === d} onClick={() => setDays(d)} className="rk-choice flex-1">{tt('days', { days: d })}</button>
        ))}
      </div>
      {s ? (
        <dl className="rk-facts">
          <dt>{tt('quotesSent')}</dt><dd>{s.quotes_sent}</dd>
          <dt>{tt('approvalRate')}</dt><dd>{pct(s.approval_rate)} ({s.quotes_approved})</dd>
          <dt>{tt('done')}</dt><dd>{s.repairs_completed}</dd>
          <dt>{tt('cancelled')}</dt><dd>{s.repairs_cancelled}</dd>
          <dt>{tt('median')}</dt><dd>{s.median_hours_to_ready == null ? '–' : tt('hours', { hours: s.median_hours_to_ready })}</dd>
          <dt>{tt('onTime')}</dt><dd>{pct(s.on_time_rate)}</dd>
          <dt>{tt('rating')}</dt><dd>{s.average_rating == null ? '–' : `${s.average_rating.toFixed(1)} (${s.reviews})`}</dd>
          <dt>{tt('revenue')}</dt><dd>{money(s.revenue_collected, s.currency)}</dd>
        </dl>
      ) : null}
      {s && s.top_categories.length > 0 ? (
        <div>
          <p className="text-sm font-medium">{tt('top')}</p>
          <ul className="text-sm">{s.top_categories.map((c) => <li key={c.category_id}>{c.name} · {c.count}</li>)}</ul>
        </div>
      ) : s ? <p className="text-sm text-[var(--text-muted)]">{tt('none')}</p> : null}
      <p className="text-xs text-[var(--text-muted)]">{tt('note')}</p>
    </div>
  );
}
