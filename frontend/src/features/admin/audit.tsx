'use client';

import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { useAuthManager } from '@/features/auth/auth-provider';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
interface Filters { entity_type: string; entity_id: string; actor_user_id: string; action: string }

/** Only send filters the API will accept (uuid fields must be valid uuids). */
export function auditQuery(f: Filters, cursor?: string | null) {
  return {
    ...(f.entity_type.trim() ? { entity_type: f.entity_type.trim() } : {}),
    ...(UUID.test(f.entity_id.trim()) ? { entity_id: f.entity_id.trim() } : {}),
    ...(UUID.test(f.actor_user_id.trim()) ? { actor_user_id: f.actor_user_id.trim() } : {}),
    ...(f.action.trim() ? { action: f.action.trim() } : {}),
    ...(cursor ? { cursor } : {}),
    limit: 50,
  };
}

export function AuditLog() {
  const t = useTranslations();
  const locale = useLocale();
  const auth = useAuthManager();
  const [draft, setDraft] = useState<Filters>({ entity_type: '', entity_id: '', actor_user_id: '', action: '' });
  const [applied, setApplied] = useState(draft);
  const q = useInfiniteQuery({
    queryKey: ['admin', 'audit', applied],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/admin/audit', { params: { query: auditQuery(applied, pageParam) } })),
    getNextPageParam: (l) => l.next_cursor ?? undefined,
  });
  const rows = q.data?.pages.flatMap((p) => p.items) ?? [];
  const fmt = (iso: string) => new Intl.DateTimeFormat(locale === 'rw' ? 'en' : locale, { dateStyle: 'short', timeStyle: 'medium' }).format(new Date(iso));
  const set = (k: keyof Filters) => (e: React.ChangeEvent<HTMLInputElement>) => setDraft({ ...draft, [k]: e.target.value });
  return (
    <div className="space-y-4">
      <form className="grid gap-3 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); setApplied(draft); }}>
        <Field label={t('admin.audit.action')} hint={t('admin.audit.actionHint')} value={draft.action} onChange={set('action')} />
        <Field label={t('admin.audit.entityType')} value={draft.entity_type} onChange={set('entity_type')} />
        <Field label={t('admin.audit.entityId')} value={draft.entity_id} onChange={set('entity_id')} error={draft.entity_id && !UUID.test(draft.entity_id.trim()) ? t('admin.audit.badId') : null} />
        <Field label={t('admin.audit.actor')} value={draft.actor_user_id} onChange={set('actor_user_id')} error={draft.actor_user_id && !UUID.test(draft.actor_user_id.trim()) ? t('admin.audit.badId') : null} />
        <div className="sm:col-span-2"><Button type="submit">{t('admin.audit.apply')}</Button></div>
      </form>
      {q.isError ? <Alert kind="error">{t('errors.generic')}</Alert> : null}
      {q.isSuccess && rows.length === 0 ? <p className="text-gray-700">{t('admin.audit.empty')}</p> : null}
      <ul className="space-y-2">
        {rows.map((r) => (
          <li key={r.id} className="space-y-1 rounded-lg border border-gray-200 bg-white p-3 text-sm">
            <p className="flex flex-wrap justify-between gap-2"><span className="font-mono font-semibold">{r.action}</span><span className="text-gray-600">{fmt(r.at)}</span></p>
            <p className="break-all text-gray-700">{r.entity_type}{r.entity_id ? ` ${r.entity_id}` : ''} · {r.actor_type}{r.actor_user_id ? ` ${r.actor_user_id}` : ''}</p>
            {Object.keys(r.meta).length ? <pre className="overflow-x-auto rounded bg-gray-50 p-2 text-xs">{JSON.stringify(r.meta)}</pre> : null}
          </li>
        ))}
      </ul>
      {q.hasNextPage ? <Button variant="secondary" loading={q.isFetchingNextPage} onClick={() => void q.fetchNextPage()}>{t('find.loadMore')}</Button> : null}
    </div>
  );
}
