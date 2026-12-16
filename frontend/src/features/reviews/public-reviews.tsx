import type { components } from '@rekebo/api-client';

type T = (key: string, values?: Record<string, string | number>) => string;
export type PublicReviews = components['schemas']['ReviewPage'];

/** Server-rendered (the Duka page ships no JavaScript): rating summary and the latest reviews. */
export function PublicReviewsSection({ data, t }: { data: PublicReviews; t: T }) {
  const { summary, items } = data;
  return (
    <section aria-labelledby="reviews-h" className="space-y-3 px-4 pt-6">
      <h2 id="reviews-h" className="text-lg font-semibold">{t('reviews.title')}</h2>
      {summary.count === 0 ? <p className="text-gray-600">{t('reviews.none')}</p> : (
        <>
          <p className="font-medium">★ {t('reviews.summary', { avg: (summary.average ?? 0).toFixed(1), count: summary.count })}</p>
          <ul className="space-y-3">
            {items.slice(0, 5).map((r) => (
              <li key={r.id} className="space-y-1 rounded-lg border border-gray-200 p-3">
                <p aria-label={t('reviews.stars', { n: r.rating })}><span aria-hidden className="text-amber-500">{'★'.repeat(r.rating)}</span><span aria-hidden className="text-gray-300">{'★'.repeat(5 - r.rating)}</span></p>
                {r.body ? <p className="whitespace-pre-wrap text-sm">{r.body}</p> : null}
                <p className="text-xs text-gray-600">{new Date(r.created_at).toISOString().slice(0, 10)} · {t('reviews.verified')}</p>
                {r.reply_text ? <p className="rounded bg-gray-50 p-2 text-sm"><strong>{t('reviews.replyLabel')}:</strong> {r.reply_text}</p> : null}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
