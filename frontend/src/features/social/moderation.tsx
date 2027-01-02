'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { input, label, Problem } from '@/features/parts/common';
import type { T } from './api';
import { Photos } from './post-card';

export function PostModeration() {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const queue = useQuery({ queryKey: ['admin', 'posts'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/posts', { params: { query: { lang: lang as 'en' } } })) });
  const decide = useMutation({
    mutationFn: async (v: { id: string; action: 'hide' | 'dismiss' | 'restore'; reason?: string }) => {
      const r = await auth.client.POST('/v1/admin/posts/{post_id}', { params: { path: { post_id: v.id } }, body: { action: v.action, reason: v.reason ?? null } });
      if (!r.response.ok) unwrap(r);
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin', 'posts'] }),
  });
  return (
    <section className="space-y-4">
      <h2 className="text-xl font-bold">{t('social.moderation.title')}</h2>
      <Problem error={queue.error ?? decide.error} />
      {queue.data?.length === 0 ? <p className="text-gray-600">{t('social.moderation.empty')}</p> : null}
      <ul className="space-y-4">
        {queue.data?.map(({ post, reasons: why, status, hidden_reason }) => (
          <li key={post.id} className="space-y-2 rounded-lg border border-gray-200 p-3">
            <p className="font-semibold">{post.shop.name}</p>
            <p className="whitespace-pre-wrap">{post.body}</p>
            <Photos photos={post.photos} />
            {why.length ? <p className="text-sm text-danger">{why.map((r) => t(`social.reason.${r}`)).join(', ')}</p> : null}
            {status === 'hidden' ? (
              <>
                <p className="text-sm text-gray-600">{t('social.posts.hidden', { reason: hidden_reason ?? '' })}</p>
                <Button variant="secondary" onClick={() => decide.mutate({ id: post.id, action: 'restore' })}>{t('social.moderation.restore')}</Button>
              </>
            ) : (
              <>
                <label className={label}>{t('social.moderation.reason')}
                  <input className={input} maxLength={200} value={reasons[post.id] ?? ''} onChange={(e) => setReasons({ ...reasons, [post.id]: e.target.value })} />
                </label>
                <div className="flex gap-2">
                  <Button variant="danger" disabled={!reasons[post.id]?.trim()} onClick={() => decide.mutate({ id: post.id, action: 'hide', reason: reasons[post.id]! })}>{t('social.moderation.hide')}</Button>
                  <Button variant="secondary" onClick={() => decide.mutate({ id: post.id, action: 'dismiss' })}>{t('social.moderation.dismiss')}</Button>
                </div>
              </>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
