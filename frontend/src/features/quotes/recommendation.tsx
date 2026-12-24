'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useQuery } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { useAuthManager } from '@/features/auth/auth-provider';
import { publicClient } from '@/lib/public-client';

const PRIORITIES = ['balanced', 'price', 'quality', 'speed', 'nearby'] as const;
type Priority = (typeof PRIORITIES)[number];
type Factor = components['schemas']['PickOut']['strengths'][number];

/** The six-factor suggestion, always with its reasons and its weights. */
export function Recommendation({ requestId, token, shops }: { requestId: string; token?: string; shops: Record<string, string> }) {
  const t = useTranslations('recommend');
  const auth = useAuthManager();
  const [priority, setPriority] = useState<Priority>('balanced');
  const found = useQuery({
    queryKey: ['quotes', requestId, 'recommendation', priority, Object.keys(shops).join(',')],
    queryFn: async () =>
      token
        ? unwrap(await publicClient().GET('/v1/public/requests/track/{token}/recommendation', { params: { path: { token }, query: { priority } } }))
        : unwrap(await auth.client.GET('/v1/me/requests/{request_id}/recommendation', { params: { path: { request_id: requestId }, query: { priority } } })),
  });
  const data = found.data;
  const names = (fs: Factor[]) => fs.map((f) => t(`factor.${f}`)).join(', ');
  const top = data?.picks?.[0];
  return (
    <section className="space-y-2 rounded-lg border border-gray-200 p-3" aria-labelledby="rec-h">
      <h3 id="rec-h" className="font-semibold">{t('title')}</h3>
      <p className="text-sm text-gray-600">{t('intro')}</p>
      <div className="flex flex-wrap gap-2" role="group" aria-label={t('title')}>
        {PRIORITIES.map((p) => (
          <button key={p} type="button" aria-pressed={p === priority} onClick={() => setPriority(p)} className={`min-h-12 rounded-full px-4 text-sm font-medium ${p === priority ? 'bg-teal-600 text-white' : 'bg-gray-100 text-gray-800'}`}>{t(`priority.${p}`)}</button>
        ))}
      </div>
      {data?.available && top ? (
        <div className="space-y-1 text-sm" aria-live="polite">
          <p className="text-base font-semibold">{t('first', { shop: shops[top.quote_id] ?? '' })}</p>
          {top.strengths.length ? <p>{t('best', { factors: names(top.strengths) })}</p> : null}
          {top.tradeoffs.length ? <p>{t('weaker', { factors: names(top.tradeoffs) })}</p> : null}
          {data.close_call ? <p>{t('closeCall')}</p> : null}
          <details>
            <summary className="min-h-12 cursor-pointer content-center">{t('how')}</summary>
            <ul>{Object.entries(data.weights ?? {}).map(([f, percent]) => <li key={f}>{t('weight', { factor: t(`factor.${f as Factor}`), percent })}</li>)}</ul>
          </details>
          <p className="text-xs text-gray-600">{t('estimate')}</p>
        </div>
      ) : null}
    </section>
  );
}
