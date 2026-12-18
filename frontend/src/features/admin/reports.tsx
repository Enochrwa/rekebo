'use client';

import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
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
      <HiddenReviews />
      <MessageReports />
    </main>
  );
}

/** Reviews hidden after a report: staff can put one back if the decision was wrong. */
function HiddenReviews() {
  const tt = useTranslations('admin.reports');
  const tr = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const list = useQuery({
    queryKey: ['admin', 'reports', 'actioned'],
    queryFn: async () => unwrap(await auth.client.GET('/v1/admin/reports', { params: { query: { status: 'actioned' } } })),
  });
  const restore = useMutation({
    mutationFn: async (reviewId: string) => unwrap(await auth.client.POST('/v1/admin/reviews/{review_id}/restore', { params: { path: { review_id: reviewId } } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin', 'reports'] }),
  });
  const items = (list.data?.items ?? []).filter((r) => r.subject_type === 'review');
  if (items.length === 0) return null;
  return (
    <section aria-labelledby="hidden-reviews-h" className="space-y-3">
      <h3 id="hidden-reviews-h" className="font-semibold">{tt('hiddenTitle')}</h3>
      <ul className="space-y-3">
        {items.map((r) => (
          <li key={r.id} className="space-y-2 rounded-lg border border-gray-200 p-3">
            <p className="font-semibold">{tr(`reviews.reportReasons.${r.reason}`)}</p>
            {r.note ? <p className="whitespace-pre-wrap text-sm">{r.note}</p> : null}
            <p className="text-xs text-gray-600">{r.handled_at ? new Date(r.handled_at).toLocaleString() : ''}</p>
            <Button variant="secondary" loading={restore.isPending} onClick={() => restore.mutate(r.subject_id)}>{tt('restore')}</Button>
          </li>
        ))}
      </ul>
      {restore.error ? <Alert kind="error">{tr(problemRef(restore.error).key as never)}</Alert> : null}
    </section>
  );
}

/** Reported chat messages: their own queue, so staff read a thread only for an open report. */
function MessageReports() {
  const tt = useTranslations('admin.reports');
  const tr = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const list = useInfiniteQuery({
    queryKey: ['admin', 'message-reports'],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/admin/message-reports', { params: { query: { status: 'open', ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const resolve = useMutation({
    mutationFn: async (v: { id: string; action: 'dismiss' | 'hide_message' }) => unwrap(await auth.client.POST('/v1/admin/message-reports/{report_id}/resolve', { params: { path: { report_id: v.id } }, body: { action: v.action } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin', 'message-reports'] }),
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  if (items.length === 0) return list.isError ? <Alert kind="error">{tr('errors.generic')}</Alert> : null;
  return (
    <section aria-labelledby="message-reports-h" className="space-y-3">
      <h3 id="message-reports-h" className="font-semibold">{tt('subject.message')} · {tt('open', { count: list.data?.pages[0]?.open_count ?? 0 })}</h3>
      <ul className="space-y-3">
        {items.map((r) => (
          <li key={r.id} className="space-y-2 rounded-lg border border-gray-200 p-3">
            <p className="font-semibold">{tr(`chat.reasons.${r.reason as 'abuse'}`)}</p>
            {r.note ? <p className="whitespace-pre-wrap text-sm">{r.note}</p> : null}
            <p className="text-xs text-gray-600">{new Date(r.created_at).toLocaleString()}</p>
            <ReportedThread reportId={r.id} />
            <div className="grid grid-cols-2 gap-2">
              <Button variant="danger" loading={resolve.isPending} onClick={() => resolve.mutate({ id: r.id, action: 'hide_message' })}>{tt('hideMessage')}</Button>
              <Button variant="secondary" loading={resolve.isPending} onClick={() => resolve.mutate({ id: r.id, action: 'dismiss' })}>{tt('dismiss')}</Button>
            </div>
          </li>
        ))}
      </ul>
      {list.hasNextPage ? <Button variant="ghost" onClick={() => void list.fetchNextPage()}>{tr('requests.loadMore')}</Button> : null}
      {resolve.error ? <Alert kind="error">{tr(problemRef(resolve.error).key as never)}</Alert> : null}
    </section>
  );
}

/** The thread around a reported message. Opening it is recorded in the audit log, so it is a click, not automatic. */
function ReportedThread({ reportId }: { reportId: string }) {
  const tt = useTranslations('admin.reports');
  const tr = useTranslations();
  const auth = useAuthManager();
  const [open, setOpen] = useState(false);
  const thread = useQuery({
    queryKey: ['admin', 'message-reports', reportId, 'conversation'],
    enabled: open,
    staleTime: 5 * 60_000,
    queryFn: async () => unwrap(await auth.client.GET('/v1/admin/message-reports/{report_id}/conversation', { params: { path: { report_id: reportId } } })),
  });
  if (!open) return <Button variant="secondary" onClick={() => setOpen(true)}>{tt('viewThread')}</Button>;
  return (
    <div className="space-y-2 rounded-lg bg-gray-50 p-2 text-sm">
      <p className="text-xs text-gray-600">{tt('audited')}</p>
      {thread.isError ? <Alert kind="error">{tr('errors.generic')}</Alert> : null}
      {thread.data ? <p className="font-semibold">{thread.data.shop_name}</p> : null}
      <ol className="space-y-1">
        {thread.data?.messages.map((m) => (
          <li key={m.id} className={`rounded p-2 ${m.reported ? 'border border-danger bg-white' : ''}`}>
            <span className="font-medium">{tr(`chat.sender.${m.sender}`)}</span>
            {m.reported ? <span className="ml-2 text-xs font-bold">{tt('reportedMark')}</span> : null}
            {m.hidden ? <span className="ml-2 text-xs">{tr('chat.hidden')}</span> : null}
            {m.body ? <p className="whitespace-pre-wrap">{m.body}</p> : null}
            {m.photos.map((p) => {
              const v = (p.variants['w480'] ?? Object.values(p.variants)[0]) as { url?: string } | undefined;
              return v?.url ? <img key={p.id} src={v.url} alt="" className="size-24 rounded object-cover" /> : null;
            })}
          </li>
        ))}
      </ol>
    </div>
  );
}
