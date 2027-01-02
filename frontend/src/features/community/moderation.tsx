'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { input, label, Problem } from '@/features/parts/common';
import type { T } from '@/features/social/api';

type Item = components['schemas']['ModerationItemOut'];

export function CommunityModeration() {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const queue = useQuery({ queryKey: ['admin', 'community'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/community')) });
  const decide = useMutation({
    mutationFn: async (v: { item: Item; action: 'hide' | 'restore' | 'dismiss' }) => {
      const r = await auth.client.POST('/v1/admin/community/{target_kind}/{target_id}', { params: { path: { target_kind: v.item.target_kind, target_id: v.item.target_id } }, body: { action: v.action, reason: reasons[v.item.target_id] ?? '' } });
      if (!r.response.ok) unwrap(r);
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin', 'community'] }),
  });
  return (
    <section className="space-y-4">
      <h2 className="text-xl font-bold">{t('community.moderation')}</h2>
      <Problem error={queue.error ?? decide.error} />
      {queue.data?.items.length === 0 ? <p className="text-gray-600">{t('community.queueEmpty')}</p> : null}
      {queue.data?.items.map((item) => (
        <div key={`${item.target_kind}-${item.target_id}`} className="rk-card space-y-2">
          {item.overdue ? <p className="font-semibold text-danger">{t('community.overdue')}</p> : null}
          <p className="whitespace-pre-wrap">{item.text}</p>
          <p className="text-sm text-gray-600">{item.reasons.map((r) => t(`community.reasons.${r}`)).join(', ')}</p>
          {item.hidden ? (
            <Button variant="secondary" onClick={() => decide.mutate({ item, action: 'restore' })}>{t('community.restore')}</Button>
          ) : (
            <>
              <label className={label}>{t('community.reason')}<input className={input} maxLength={200} value={reasons[item.target_id] ?? ''} onChange={(e) => setReasons({ ...reasons, [item.target_id]: e.target.value })} /></label>
              <Button variant="danger" disabled={!reasons[item.target_id]?.trim()} onClick={() => decide.mutate({ item, action: 'hide' })}>{t('community.hide')}</Button>
              <Button variant="secondary" onClick={() => decide.mutate({ item, action: 'dismiss' })}>{t('community.dismiss')}</Button>
            </>
          )}
        </div>
      ))}
    </section>
  );
}
