'use client';

import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';
import { Stars } from './review-form';

type Review = { id: string; rating: number; body?: string | null; created_at: string; reply_text?: string | null; status?: string };

function ReplyBox({ businessId, review }: { businessId: string; review: Review }) {
  const tt = useTranslations('reviews');
  const tr = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [text, setText] = useState('');
  const send = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/reviews/{review_id}/reply', { params: { path: { business_id: businessId, review_id: review.id } }, body: { text } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['biz', businessId, 'reviews'] }),
  });
  return (
    <div className="space-y-2">
      <label className="block text-sm font-medium" htmlFor={`r-${review.id}`}>{tt('reply')}</label>
      <p className="text-xs text-gray-600">{tt('replyHelp')}</p>
      <textarea id={`r-${review.id}`} rows={2} maxLength={400} value={text} onChange={(e) => setText(e.target.value)} className="w-full rounded-lg border border-gray-300 p-3" />
      <Button disabled={text.trim().length < 2} loading={send.isPending} onClick={() => send.mutate()}>{tt('reply')}</Button>
      {send.error ? <Alert kind="error">{tr(problemRef(send.error).key as never)}</Alert> : null}
    </div>
  );
}

export function ShopReviews({ businessId }: { businessId: string }) {
  const tt = useTranslations('reviews');
  const auth = useAuthManager();
  const list = useInfiniteQuery({
    queryKey: ['biz', businessId, 'reviews'],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/businesses/{business_id}/reviews', { params: { path: { business_id: businessId }, query: { ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const first = list.data?.pages[0];
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <main className="space-y-4 p-6 pb-16">
      <h2 className="text-lg font-semibold">{tt('title')}</h2>
      {first && first.summary.count > 0 ? <p className="font-medium">{tt('summary', { avg: first.summary.average?.toFixed(1) ?? '–', count: first.summary.count })}</p> : null}
      {list.isSuccess && items.length === 0 ? <p className="text-gray-600">{tt('none')}</p> : null}
      <ul className="space-y-3">
        {items.map((r) => (
          <li key={r.id} className="space-y-2 rounded-lg border border-gray-200 p-3">
            <Stars value={r.rating} label={tt('stars', { n: r.rating })} />
            {r.status === 'hidden' ? <p className="text-sm font-medium text-red-800">{tt('hidden')}</p> : null}
            {r.body ? <p className="whitespace-pre-wrap text-sm">{r.body}</p> : null}
            <p className="text-xs text-gray-600">{new Date(r.created_at).toLocaleDateString()} · {tt('verified')}</p>
            {r.reply_text ? <p className="rounded bg-gray-50 p-2 text-sm"><strong>{tt('replyLabel')}:</strong> {r.reply_text}</p> : r.status === 'hidden' ? null : <ReplyBox businessId={businessId} review={r} />}
          </li>
        ))}
      </ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{tt('title')} +</Button> : null}
    </main>
  );
}
