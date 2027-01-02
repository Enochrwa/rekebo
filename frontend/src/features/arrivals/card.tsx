'use client';

import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useEffect, useState, type ReactNode } from 'react';
import { money } from '@/features/quotes/lib';
import type { T } from '@/features/social/api';
import { pickVariant } from '@/lib/format';
import { timeLeft, type Arrival } from './api';

export function Countdown({ releasedAt }: { releasedAt: string }) {
  const t = useTranslations() as unknown as T;
  // Only ever rendered from data fetched in the browser, so the reader's clock is safe to use.
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 30_000);
    return () => clearInterval(timer);
  }, []);
  return <p className="font-semibold text-teal-700">{t('arrivals.dropsIn', timeLeft(releasedAt, now))}</p>;
}

export function Price({ item }: { item: Arrival }) {
  const t = useTranslations() as unknown as T;
  return (
    <p>
      <span className="text-lg font-semibold">{money(item.price, item.currency)}</span>
      {item.previous_price ? <span className="ml-2 text-sm text-gray-600">{t('arrivals.was', { price: money(item.previous_price, item.currency) })}</span> : null}
    </p>
  );
}

export function Stock({ item }: { item: Arrival }) {
  const t = useTranslations() as unknown as T;
  if (item.availability === 'upcoming') return <Countdown releasedAt={item.released_at} />;
  return <p className="text-sm text-gray-600">{item.availability === 'sold_out' ? t('arrivals.soldOut') : t('arrivals.inStock', { count: item.quantity ?? 0 })}</p>;
}

export function ArrivalCard({ item, children }: { item: Arrival; children?: ReactNode }) {
  const t = useTranslations() as unknown as T;
  const cover = item.photos[0];
  return (
    <article className={`rk-card space-y-2 ${item.shop.verification_tier === 'verified' || item.shop.verification_tier === 'trusted' ? 'rk-verified' : ''}`}>
      {cover ? <img src={pickVariant(cover.variants, ['w480'])?.url} alt="" loading="lazy" className="h-48 w-full rounded-lg bg-gray-100 object-cover" /> : null}
      <h3 className="font-semibold">
        <Link href={`/arrivals/${item.id}`} className="text-teal-700 underline">{item.title}</Link>
      </h3>
      <p className="text-sm text-gray-600">{`${item.shop.name} · ${item.category_name} · ${t(`arrivals.condition.${item.condition}`)}`}</p>
      <Price item={item} />
      <Stock item={item} />
      {item.sizes.length ? <p className="text-sm text-gray-600">{t('arrivals.sizes', { sizes: item.sizes.join(', ') })}</p> : null}
      {children}
    </article>
  );
}
