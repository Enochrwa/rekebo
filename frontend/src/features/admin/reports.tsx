'use client';

import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';

export function ReportsQueue() {
  const tt = useTranslations('admin.reports');
  const tr = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const list = useInfiniteQuery({
    queryKey: ['admin', 'reports'],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/admin/reports', { params: { query: { status: 'open', ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const resolve = useMutation({
    mutationFn: async (v: { id: string; action: 'dismiss' | 'hide_review' }) => unwrap(await auth.client.POST('/v1/admin/reports/{report_id}/resolve', { params: { path: { report_id: v.id } }, body: { action: v.action } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin', 'reports'] }),
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <main className="space-y-4 p-6 pb-16">
      <h2 className="text-lg font-semibold">{tt('title')}{list.data ? ` · ${tt('open', { count: list.data.pages[0]?.open_count ?? 0 })}` : ''}</h2>
      {list.isSuccess && items.length === 0 ? <p className="text-gray-600">{tt('empty')}</p> : null}
      <ul className="space-y-3">
        {items.map((r) => (
          <li key={r.id} className="space-y-2 rounded-lg border border-gray-200 p-3">
            <p className="font-semibold">{tt(`subject.${r.subject_type}`)} · {tr(`reviews.reportReasons.${r.reason}`)}</p>
            {r.note ? <p className="whitespace-pre-wrap text-sm">{r.note}</p> : null}
            <p className="text-xs text-gray-600">{new Date(r.created_at).toLocaleString()}</p>
            <div className="grid grid-cols-2 gap-2">
              {r.subject_type === 'review' ? <Button variant="danger" loading={resolve.isPending} onClick={() => resolve.mutate({ id: r.id, action: 'hide_review' })}>{tt('hide')}</Button> : <span />}
              <Button variant="secondary" loading={resolve.isPending} onClick={() => resolve.mutate({ id: r.id, action: 'dismiss' })}>{tt('dismiss')}</Button>
            </div>
          </li>
        ))}
      </ul>
      {resolve.error ? <Alert kind="error">{tr(problemRef(resolve.error).key as never)}</Alert> : null}
    </main>
  );
}
