'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import Link from 'next/link';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager, useAuthState } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';

export function useClaims() {
  const auth = useAuthManager();
  const { status } = useAuthState();
  return useQuery({
    queryKey: ['me', 'claims'],
    enabled: status === 'authenticated',
    queryFn: async () => unwrap(await auth.client.GET('/v1/me/claims')),
  });
}

export function useClaimActions() {
  const auth = useAuthManager();
  const qc = useQueryClient();
  const done = () => Promise.all([qc.invalidateQueries({ queryKey: ['me', 'claims'] }), qc.invalidateQueries({ queryKey: ['me', 'businesses'] })]);
  const accept = useMutation({
    mutationFn: async (id: string) => unwrap(await auth.client.POST('/v1/me/claims/{claim_id}/accept', { params: { path: { claim_id: id } } })),
    onSuccess: done,
  });
  const decline = useMutation({
    mutationFn: async (id: string) => {
      const r = await auth.client.POST('/v1/me/claims/{claim_id}/decline', { params: { path: { claim_id: id } } });
      if (!r.response.ok) unwrap(r);
    },
    onSuccess: done,
  });
  return { accept, decline };
}

/** "A field agent set up a shop for you" — accept or decline. Used on /me/claims and as a banner. */
export function ClaimsList() {
  const t = useTranslations();
  const locale = useLocale();
  const claims = useClaims();
  const { accept, decline } = useClaimActions();
  const error = accept.error ?? decline.error;
  const fmt = (iso: string) => new Intl.DateTimeFormat(locale === 'rw' ? 'en' : locale, { dateStyle: 'medium' }).format(new Date(iso));
  return (
    <div className="space-y-4">
      {error ? <Alert kind="error">{t(problemRef(error).key)}</Alert> : null}
      {claims.isError ? <Alert kind="error">{t('errors.generic')}</Alert> : null}
      {claims.isSuccess && claims.data.length === 0 ? <p className="text-gray-600">{t('claims.empty')}</p> : null}
      <ul className="space-y-3">
        {(claims.data ?? []).map((c) => (
          <li key={c.id} className="space-y-3 rounded-lg border border-gold-500 bg-gold-50 p-4">
            <h2 className="text-lg font-semibold">{c.business_name}</h2>
            <p className="text-sm text-gray-800">{t('claims.explain', { name: c.business_name })}</p>
            <p className="text-sm text-gray-600">{t('claims.expires', { date: fmt(c.expires_at) })}</p>
            <Link href={`/${c.business_slug}`} className="text-sm text-teal-700 underline">{t('shop.view')}</Link>
            <div className="flex flex-col gap-2 sm:flex-row">
              <Button loading={accept.isPending && accept.variables === c.id} onClick={() => accept.mutate(c.id)}>{t('claims.accept')}</Button>
              <Button variant="secondary" loading={decline.isPending && decline.variables === c.id} onClick={() => decline.mutate(c.id)}>{t('claims.decline')}</Button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Prominent notice on account / dashboard home when claims are waiting. Renders nothing otherwise. */
export function ClaimsBanner() {
  const t = useTranslations();
  const claims = useClaims();
  const n = claims.data?.length ?? 0;
  if (n === 0) return null;
  return (
    <section aria-label={t('claims.title')} className="space-y-2 rounded-lg border-2 border-gold-500 bg-gold-50 p-4">
      <p className="font-semibold">{t('claims.banner', { count: n })}</p>
      <Link href="/me/claims" className="flex min-h-12 items-center justify-center rounded-lg bg-teal-600 font-semibold text-white">{t('claims.review')}</Link>
    </section>
  );
}
