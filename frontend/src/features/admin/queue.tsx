'use client';

import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';

const STATUSES = ['pending', 'needs_info', 'approved', 'rejected', 'withdrawn'] as const;

export function VerificationQueue({ initialQa = false }: { initialQa?: boolean }) {
  const t = useTranslations();
  const locale = useLocale();
  const auth = useAuthManager();
  const [tab, setTab] = useState<'open' | 'qa'>(initialQa ? 'qa' : 'open');
  const [status, setStatus] = useState<string>('');
  const q = useInfiniteQuery({
    queryKey: ['admin', 'queue', tab, status],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) =>
      unwrap(await auth.client.GET('/v1/admin/verification-queue', {
        params: { query: { ...(tab === 'qa' ? { qa_pending: true } : status ? { status: [status] } : {}), ...(pageParam ? { cursor: pageParam } : {}) } },
      })),
    getNextPageParam: (l) => l.next_cursor ?? undefined,
  });
  const rows = q.data?.pages.flatMap((p) => p.items) ?? [];
  const fmt = (iso: string) => new Intl.DateTimeFormat(locale === 'rw' ? 'en' : locale, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(iso));
  return (
    <div className="space-y-4">
      <div role="tablist" className="grid grid-cols-2 gap-2">
        {(['open', 'qa'] as const).map((k) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={`min-h-12 rounded-lg text-sm font-semibold ${tab === k ? 'bg-teal-600 text-white' : 'bg-gray-100'}`}>{t(`admin.queue.tabs.${k}`)}</button>)}
      </div>
      {tab === 'open' ? (
        <label className="block space-y-1 text-sm font-medium">{t('admin.queue.status')}
          <select value={status} onChange={(e) => setStatus(e.target.value)} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-2 text-base font-normal">
            <option value="">{t('admin.queue.allOpen')}</option>
            {STATUSES.map((s) => <option key={s} value={s}>{t(`verification.status.${s}`)}</option>)}
          </select>
        </label>
      ) : <p className="text-sm text-gray-700">{t('admin.queue.qaHint')}</p>}
      {q.isError ? <Alert kind="error">{t('errors.generic')}</Alert> : null}
      {q.isSuccess && rows.length === 0 ? <p className="rounded-lg border border-dashed border-gray-300 p-6 text-center text-gray-700">{t('admin.queue.empty')}</p> : null}
      <ul className="space-y-2">
        {rows.map((r) => (
          <li key={r.id}>
            <Link href={`/admin/queue/${r.id}`} className="block space-y-1 rounded-lg border border-gray-200 bg-white p-3 hover:bg-gray-50">
              <span className="flex items-center justify-between gap-2"><span className="font-semibold">{r.business_name}</span><span className="rounded-full bg-gray-100 px-2 py-0.5 text-xs">{t(`verification.status.${r.status}`)}</span></span>
              <span className="block text-sm text-gray-600">{t(`duka.tier.${r.current_tier}`)} → {t(`duka.tier.${r.requested_tier}`)} · {t(`admin.queue.source.${r.source}`)} · {t('verification.evidenceCount', { count: r.evidence_count })}</span>
              <span className="block text-xs text-gray-500">{fmt(r.created_at)}{r.qa_state ? ` · QA: ${r.qa_state}` : ''}</span>
            </Link>
          </li>
        ))}
      </ul>
      {q.hasNextPage ? <Button variant="secondary" loading={q.isFetchingNextPage} onClick={() => void q.fetchNextPage()}>{t('find.loadMore')}</Button> : null}
    </div>
  );
}
