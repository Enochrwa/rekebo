'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';
import { apiLang } from '@/lib/public-client';

/** Managers hand a repair to a technician. Members who may not assign get a 403 and see nothing. */
export function AssignTechnician({ businessId, ticketId, etag, current }: { businessId: string; ticketId: string; etag: string; current: string | null }) {
  const t = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const members = useQuery({ queryKey: ['biz', businessId, 'members'], retry: false, queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/members', { params: { path: { business_id: businessId } } })) });
  const roster = Array.isArray(members.data) ? members.data : [];
  const me = roster.find((m) => m.is_me);
  const [pick, setPick] = useState<string>(current ?? '');
  const assign = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/tickets/{ticket_id}/assign', { params: { path: { business_id: businessId, ticket_id: ticketId }, header: { 'If-Match': etag } as never, query: { lang: apiLang() } }, body: { technician_user_id: pick || null } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['biz', businessId] }),
    onError: () => qc.invalidateQueries({ queryKey: ['biz', businessId] }),
  });
  if (!me || (me.role !== 'owner' && me.role !== 'manager')) return null;
  const staff = roster.filter((m) => m.role === 'technician' || m.role === 'manager' || m.role === 'owner');
  return (
    <section aria-labelledby="assign-h" className="space-y-2 rounded-lg border border-gray-200 p-3">
      <h3 id="assign-h" className="font-semibold">{t('repairs.assign.title')}</h3>
      <p className="text-sm text-gray-600">{t('repairs.assign.help')}</p>
      <select aria-label={t('repairs.assign.title')} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3" value={pick} onChange={(e) => setPick(e.target.value)}>
        <option value="">{t('repairs.assign.none')}</option>
        {staff.map((m) => <option key={m.user_id} value={m.user_id}>{(m.display_name ?? m.phone_masked ?? m.user_id.slice(0, 6)) + (m.is_me ? ` (${t('repairs.assign.you')})` : '')}</option>)}
      </select>
      {assign.error ? <Alert kind="error">{t(problemRef(assign.error).key as never)}</Alert> : null}
      <Button variant="secondary" loading={assign.isPending} disabled={pick === (current ?? '')} onClick={() => assign.mutate()}>{t('repairs.assign.save')}</Button>
    </section>
  );
}
