'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager, useAuthState } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';
import { deviceName, type T } from './lib';

/** On a repair: say which of my devices it was, so the repair lands on that device's verified history. */
export function LinkDevice({ requestId }: { requestId: string }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const signedIn = useAuthState().status === 'authenticated';
  const qc = useQueryClient();
  const key = ['request-device', requestId];
  const linked = useQuery({ enabled: signedIn, queryKey: key, retry: false, queryFn: async () => unwrap(await auth.client.GET('/v1/me/requests/{request_id}/device', { params: { path: { request_id: requestId } } })) });
  const mine = useQuery({ enabled: signedIn, queryKey: ['me', 'devices'], queryFn: async () => unwrap(await auth.client.GET('/v1/me/devices', { params: { query: {} } })) });
  const [choice, setChoice] = useState('');
  const save = useMutation({
    mutationFn: async () => unwrap(await auth.client.PUT('/v1/me/requests/{request_id}/device', { params: { path: { request_id: requestId } }, body: { device_id: choice } })),
    onSuccess: (d) => { qc.setQueryData(key, d); void qc.invalidateQueries({ queryKey: ['me', 'devices'] }); },
  });
  if (!signedIn || !linked.data) return null;
  const items = mine.data?.items ?? [];
  const current = linked.data.device;
  return (
    <section aria-labelledby="link-h" className="space-y-2 rounded-lg border border-gray-200 p-3" data-testid="link-device">
      <h3 id="link-h" className="font-semibold">{t('passport.link.title')}</h3>
      <p className="text-sm text-gray-600">{t('passport.link.help')}</p>
      {current ? (
        <p className="text-sm">{t('passport.link.linked', { name: deviceName(current) })} {linked.data.recorded ? `· ${t('passport.link.recorded')}` : ''} <Link className="underline" href={`/me/devices/${current.id}`}>{t('passport.link.open')}</Link></p>
      ) : <p className="text-sm">{t('passport.link.none')}</p>}
      {items.length > 0 ? (
        <div className="flex gap-2">
          <select aria-label={t('passport.link.choose')} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3" value={choice} onChange={(e) => setChoice(e.target.value)}>
            <option value="">{t('passport.link.choose')}</option>
            {items.filter((d) => d.status === 'active' && d.id !== current?.id).map((d) => <option key={d.id} value={d.id}>{deviceName(d)}</option>)}
          </select>
          <Button className="!w-auto" loading={save.isPending} disabled={!choice} onClick={() => save.mutate()}>{t('passport.link.save')}</Button>
        </div>
      ) : null}
      {save.error ? <Alert kind="error">{t(problemRef(save.error).key)}</Alert> : null}
    </section>
  );
}
