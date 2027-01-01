import type { components } from '@rekebo/api-client';

type T = (key: string, values?: Record<string, string | number>) => string;
export type PublicArrivals = components['schemas']['ArrivalPage'];

/** Server-rendered on the shop page, which ships no JavaScript: every action is a plain link. */
export function PublicArrivalsSection({ onSale, coming, t }: { onSale: PublicArrivals | null; coming: PublicArrivals | null; t: T }) {
  const items = [...(coming?.items ?? []), ...(onSale?.items ?? [])];
  if (!items.length) return null;
  const money = (n: number, currency: string) => `${new Intl.NumberFormat('en', { maximumFractionDigits: 0 }).format(n)} ${currency}`;
  return (
    <section id="arrivals" aria-labelledby="arrivals-h" className="space-y-3 px-4 pt-6">
      <h2 id="arrivals-h" className="text-lg font-semibold">{t('arrivals.title')}</h2>
      <ul className="space-y-3">
        {items.map((a) => {
          const photo = a.photos[0]?.variants as Record<string, { url: string; width: number; height: number }> | undefined;
          const main = photo?.['w480'];
          return (
            <li key={a.id} className="space-y-1 rounded-lg border border-gray-200 p-3">
              {main ? <img src={main.url} width={main.width} height={main.height} loading="lazy" alt="" className="h-auto w-full rounded-lg bg-gray-100" /> : null}
              <a href={`/arrivals/${a.id}`} className="font-semibold text-teal-700 underline">{a.title}</a>
              <p className="text-sm">
                {money(a.price, a.currency)}
                {a.previous_price ? ` · ${t('arrivals.was', { price: money(a.previous_price, a.currency) })}` : ''}
              </p>
              <p className="text-xs text-gray-600">
                {a.availability === 'upcoming'
                  ? t('arrivals.dropsAt', { date: new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Africa/Kigali' }).format(new Date(a.released_at)) })
                  : a.availability === 'sold_out' ? t('arrivals.soldOut') : t(`arrivals.condition.${a.condition}`)}
              </p>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
