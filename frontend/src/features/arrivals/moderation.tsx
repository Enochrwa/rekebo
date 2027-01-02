'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { input, label, Problem } from '@/features/parts/common';
import type { T } from '@/features/social/api';
import { ArrivalCard } from './card';

export function ArrivalModeration() {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const queue = useQuery({ queryKey: ['admin', 'arrivals'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/arrivals', { params: { query: { lang: lang as 'en' } } })) });
  const decide = useMutation({
    mutationFn: async (v: { id: string; action: 'hide' | 'dismiss' | 'restore'; reason?: string }) => {
      const r = await auth.client.POST('/v1/admin/arrivals/{arrival_id}', { params: { path: { arrival_id: v.id } }, body: { action: v.action, reason: v.reason ?? null } });
      if (!r.response.ok) unwrap(r);
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin', 'arrivals'] }),
  });
  return (
    <section className="space-y-4">
      <h2 className="text-xl font-bold">{t('arrivals.moderation.title')}</h2>
      <Problem error={queue.error ?? decide.error} />
      {queue.data?.length === 0 ? <p className="text-gray-600">{t('arrivals.moderation.empty')}</p> : null}
      {queue.data?.map(({ arrival, reasons: why, status, hidden_reason }) => (
        <ArrivalCard key={arrival.id} item={arrival}>
          {arrival.description ? <p className="whitespace-pre-wrap text-sm">{arrival.description}</p> : null}
          {why.length ? <p className="text-sm text-danger">{why.map((r) => t(`social.reason.${r}`)).join(', ')}</p> : null}
          {status === 'hidden' ? (
            <>
              <p className="text-sm text-gray-600">{t('arrivals.shop.hidden', { reason: hidden_reason ?? '' })}</p>
              <Button variant="secondary" onClick={() => decide.mutate({ id: arrival.id, action: 'restore' })}>{t('social.moderation.restore')}</Button>
            </>
          ) : (
            <>
              <label className={label}>{t('social.moderation.reason')}
                <input className={input} maxLength={200} value={reasons[arrival.id] ?? ''} onChange={(e) => setReasons({ ...reasons, [arrival.id]: e.target.value })} />
              </label>
              <Button variant="danger" disabled={!reasons[arrival.id]?.trim()} onClick={() => decide.mutate({ id: arrival.id, action: 'hide', reason: reasons[arrival.id]! })}>{t('social.moderation.hide')}</Button>
              <Button variant="secondary" onClick={() => decide.mutate({ id: arrival.id, action: 'dismiss' })}>{t('social.moderation.dismiss')}</Button>
            </>
          )}
        </ArrivalCard>
      ))}
    </section>
  );
}
