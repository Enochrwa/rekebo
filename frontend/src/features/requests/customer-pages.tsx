'use client';

import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { apiLang, publicClient } from '@/lib/public-client';
import { CustomerChat } from '@/features/conversations/customer-chat';
import { QuoteCompare } from '@/features/quotes/compare';
import { TicketPanel } from '@/features/tickets/customer-ticket';
import { isClosed, RequestView } from './request-view';

/** Poll fast while matching, slowly while waiting for answers, not at all once closed. */
export const pollEvery = (status: string | undefined): number | false =>
  !status || isClosed(status) ? false : status === 'open' ? 3_000 : 30_000;

const Loading = () => <div role="status" aria-busy="true" className="p-6 text-gray-600">…</div>;

export function TrackPage({ token }: { token: string }) {
  const t = useTranslations();
  const qc = useQueryClient();
  const client = publicClient();
  // Message notifications link to `/track/{token}?chat={business_id}`.
  const [chatWith] = useState(() => (typeof window === 'undefined' ? null : new URLSearchParams(window.location.search).get('chat')));
  const params = { path: { token }, query: { lang: apiLang() } };
  const request = useQuery({
    queryKey: ['track', token],
    queryFn: async () => unwrap(await client.GET('/v1/public/requests/track/{token}', { params })),
    refetchInterval: (q) => pollEvery(q.state.data?.status),
    retry: false,
  });
  const cancel = useMutation({
    mutationFn: async () => unwrap(await client.POST('/v1/public/requests/track/{token}/cancel', { params })),
    onSuccess: (data) => qc.setQueryData(['track', token], data),
  });
  if (request.isError) return <main className="mx-auto max-w-md p-6"><Alert kind="error">{t('requests.notFound')}</Alert></main>;
  if (!request.data) return <Loading />;
  const d = request.data;
  return (
    <CustomerChat requestId={d.id} linkOnly initialBusinessId={chatWith}>
      <RequestView data={d} onCancel={() => cancel.mutate()} cancelling={cancel.isPending} extra={<><TicketPanel requestId={d.id} who={{ kind: 'track', token }} enabled={d.status === 'approved'} /><QuoteCompare requestId={d.id} who={{ kind: 'track', token }} enabled={d.status === 'matched' || d.status === 'approved'} /></>} />
    </CustomerChat>
  );
}

export function MyRequestPage({ id }: { id: string }) {
  const t = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const params = { path: { request_id: id }, query: { lang: apiLang() } };
  const request = useQuery({
    queryKey: ['me', 'request', id],
    queryFn: async () => unwrap(await auth.client.GET('/v1/me/requests/{request_id}', { params })),
    refetchInterval: (q) => pollEvery(q.state.data?.status),
    retry: false,
  });
  const cancel = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/me/requests/{request_id}/cancel', { params })),
    onSuccess: (data) => qc.setQueryData(['me', 'request', id], data),
  });
  if (request.isError) return <main className="mx-auto max-w-md p-6"><Alert kind="error">{t('requests.notFound')}</Alert></main>;
  if (!request.data) return <Loading />;
  const d = request.data;
  return (
    <CustomerChat requestId={d.id} linkOnly={false}>
      <RequestView data={d} onCancel={() => cancel.mutate()} cancelling={cancel.isPending} extra={<><TicketPanel requestId={d.id} who={{ kind: 'me' }} enabled={d.status === 'approved'} /><QuoteCompare requestId={d.id} who={{ kind: 'me' }} enabled={d.status === 'matched' || d.status === 'approved'} /></>} />
    </CustomerChat>
  );
}

export function MyRequests() {
  const t = useTranslations();
  const auth = useAuthManager();
  const list = useInfiniteQuery({
    queryKey: ['me', 'requests'],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) =>
      unwrap(await auth.client.GET('/v1/me/requests', { params: { query: { lang: apiLang(), ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
      <h1 className="text-2xl font-bold">{t('requests.mine')}</h1>
      {list.isError ? <Alert kind="error">{t('errors.generic')}</Alert> : null}
      {list.isSuccess && items.length === 0 ? <p className="text-gray-600">{t('requests.empty')}</p> : null}
      <ul className="space-y-2">
        {items.map((r) => (
          <li key={r.id}>
            <Link href={`/me/requests/${r.id}`} className="block space-y-1 rounded-lg border border-gray-200 p-3 hover:bg-gray-50">
              <span className="block font-semibold">{r.category_name}</span>
              <span className="block truncate text-sm">{r.description}</span>
              <span className="block text-sm text-teal-800">{t(`requests.status.${r.status}`)}{r.quote_count > 0 ? ` · ${t('quotes.count', { count: r.quote_count })}` : ''}</span>
            </Link>
          </li>
        ))}
      </ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{t('requests.loadMore')}</Button> : null}
      <Link href="/request" className="flex min-h-12 items-center justify-center rounded-lg bg-teal-600 font-semibold text-white">{t('requests.new')}</Link>
    </main>
  );
}
