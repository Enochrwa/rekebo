'use client';

import { messageFor, unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState, type FormEvent } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { useAuthManager } from '@/features/auth/auth-provider';

/** Codes are shown on the technician's own passport; keep what was typed readable but tolerant. */
export const normaliseCode = (raw: string): string => raw.trim().replace(/[\s-]+/g, '').toUpperCase();
export const validCode = (raw: string): boolean => { const n = normaliseCode(raw).length; return n >= 8 && n <= 24; };

/** A shop vouches for people on its team (S8-02). Owners and managers only; withdraws its own. */
export function Endorsements({ businessId }: { businessId: string }) {
  const t = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const path = { business_id: businessId };
  const key = ['biz', businessId, 'endorsements'];
  const [code, setCode] = useState('');
  const [done, setDone] = useState(false);

  const list = useQuery({ queryKey: key, queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/technicians', { params: { path } })) });
  const add = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/technicians', { params: { path }, body: { code: normaliseCode(code) } })),
    onSuccess: async () => { setCode(''); setDone(true); await qc.invalidateQueries({ queryKey: key }); },
    onError: () => setDone(false),
  });
  const withdraw = useMutation({
    mutationFn: async (id: string) => {
      const r = await auth.client.DELETE('/v1/businesses/{business_id}/technicians/{endorsement_id}', { params: { path: { ...path, endorsement_id: id } } });
      if (!r.response.ok && r.response.status !== 404) unwrap(r);
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: key }),
  });

  function submit(e: FormEvent) { e.preventDefault(); setDone(false); add.mutate(); }
  const failure = add.error ?? withdraw.error ?? list.error;

  return (
    <section aria-labelledby="endorse-h" className="space-y-3">
      <h2 id="endorse-h" className="text-lg font-semibold">{t('shop.endorse.title')}</h2>
      <p className="text-sm text-gray-700">{t('shop.endorse.intro')}</p>
      {list.data && list.data.length === 0 ? <p className="text-gray-600">{t('shop.endorse.empty')}</p> : null}
      <ul className="divide-y divide-gray-100 rounded-lg border border-gray-200 bg-white empty:hidden">
        {(list.data ?? []).map((e) => (
          <li key={e.id} className="flex flex-wrap items-center justify-between gap-2 p-3">
            <span className="font-medium">{e.technician_name}</span>
            <span className="flex items-center gap-3">
              <Link href={`/t/${e.technician_code}`} className="text-sm underline">{t('shop.endorse.view')}</Link>
              <button type="button" className="min-h-10 px-2 text-sm text-danger underline" disabled={withdraw.isPending} onClick={() => withdraw.mutate(e.id)}>{t('shop.endorse.withdraw')}</button>
            </span>
          </li>
        ))}
      </ul>
      <form onSubmit={submit} className="space-y-3 rounded-lg border border-gray-200 p-3" noValidate>
        <Field label={t('shop.endorse.code')} value={code} autoCapitalize="characters" autoComplete="off" onChange={(e) => setCode(e.target.value)} />
        {failure ? <Alert kind="error">{t(messageFor(failure).key)}</Alert> : null}
        {done ? <Alert kind="success">{t('shop.endorse.done')}</Alert> : null}
        <Button type="submit" loading={add.isPending} disabled={!validCode(code)}>{t('shop.endorse.add')}</Button>
      </form>
    </section>
  );
}
