'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { input, Problem } from '@/features/parts/common';
import type { T } from '@/features/social/api';
import { pickVariant } from '@/lib/format';
import { Discussion } from '@/features/community/discuss';
import { useWatches } from './api';
import { Price, Stock } from './card';

const REASONS = ['spam', 'scam', 'offensive', 'not_true', 'other'] as const;

function Report({ id }: { id: string }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<(typeof REASONS)[number]>('not_true');
  const send = useMutation({
    mutationFn: async () => {
      const r = await auth.client.POST('/v1/arrivals/{arrival_id}/reports', { params: { path: { arrival_id: id } }, body: { reason } });
      if (!r.response.ok) unwrap(r);
    },
  });
  if (send.isSuccess) return <Alert kind="success">{t('social.reportSent')}</Alert>;
  if (!open) return <Button variant="ghost" onClick={() => setOpen(true)}>{t('arrivals.report')}</Button>;
  return (
    <div className="space-y-2">
      <select aria-label={t('arrivals.report')} className={input} value={reason} onChange={(e) => setReason(e.target.value as typeof reason)}>
        {REASONS.map((r) => <option key={r} value={r}>{t(`social.reason.${r}`)}</option>)}
      </select>
      <Problem error={send.error} />
      <Button variant="secondary" loading={send.isPending} onClick={() => send.mutate()}>{t('social.reportSend')}</Button>
    </div>
  );
}

export function ArrivalDetail({ id }: { id: string }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const { signedIn, toggle, find } = useWatches(lang);
  const item = useQuery({
    queryKey: ['arrival', id, lang],
    retry: false,
    queryFn: async () => unwrap(await auth.client.GET('/v1/public/arrivals/{arrival_id}', { params: { path: { arrival_id: id }, query: { lang: lang as 'en' } } })),
  });
  const a = item.data;
  if (!a) return <div className="space-y-3"><Problem error={item.error} /><Link href="/arrivals" className="text-teal-700 underline">{t('arrivals.browseAll')}</Link></div>;
  const watch = find(a.id);
  return (
    <article className="space-y-3">
      <ul className="flex gap-2 overflow-x-auto">
        {a.photos.map((p) => (
          <li key={p.id} className="w-full shrink-0">
            <img src={pickVariant(p.variants, ['w1600', 'w480'])?.url} alt="" className="max-h-96 w-full rounded-2xl bg-gray-100 object-contain" />
          </li>
        ))}
      </ul>
      <h1 className="rk-title">{a.title}</h1>
      <p className="text-sm text-gray-600">{[a.category_name, a.device_model_name, t(`arrivals.condition.${a.condition}`)].filter(Boolean).join(' · ')}</p>
      <Price item={a} />
      <Stock item={a} />
      {a.sizes.length ? <p>{t('arrivals.sizes', { sizes: a.sizes.join(', ') })}</p> : null}
      {a.description ? <p className="whitespace-pre-wrap" lang={a.lang}>{a.description}</p> : null}
      <p><Link href={`/${a.shop.slug}`} prefetch={false} className="font-semibold text-teal-700 underline">{`${t('arrivals.visitShop')}: ${a.shop.name}`}</Link></p>
      <Problem error={toggle.error} />
      {signedIn ? (
        <div className="space-y-2">
          {a.availability === 'upcoming' ? (
            <Button loading={toggle.isPending} aria-pressed={!!watch?.reminder} onClick={() => toggle.mutate({ id: a.id, kind: 'reminder', on: !watch?.reminder })}>
              {t(watch?.reminder ? 'arrivals.notifying' : 'arrivals.notifyMe')}
            </Button>
          ) : null}
          <Button variant="secondary" aria-pressed={!!watch?.saved} onClick={() => toggle.mutate({ id: a.id, kind: 'saved', on: !watch?.saved })}>
            {t(watch?.saved ? 'arrivals.saved' : 'arrivals.save')}
          </Button>
          <p className="text-sm text-gray-600">{t('arrivals.saveHint')}</p>
          <Report id={a.id} />
        </div>
      ) : (
        <Link href={`/login?next=${encodeURIComponent(`/arrivals/${a.id}`)}`} className="rk-btn rk-btn-primary">{t('arrivals.signInToSave')}</Link>
      )}
      <Discussion kind="arrival" id={a.id} title={a.title} />
    </article>
  );
}
