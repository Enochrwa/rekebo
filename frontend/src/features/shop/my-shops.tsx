'use client';

import { messageFor, unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { ClaimsBanner } from '@/features/claims/claims';
import { useAuthManager } from '@/features/auth/auth-provider';

export function MyShops() {
  const t = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const router = useRouter();
  const shops = useQuery({ queryKey: ['me', 'businesses'], queryFn: async () => unwrap(await auth.client.GET('/v1/me/businesses')) });
  const invites = useQuery({ queryKey: ['me', 'invitations'], queryFn: async () => unwrap(await auth.client.GET('/v1/me/invitations')) });
  const accept = useMutation({
    mutationFn: async (id: string) => unwrap(await auth.client.POST('/v1/invitations/{invitation_id}/accept', { params: { path: { invitation_id: id } } })),
    onSuccess: async (r) => {
      await qc.invalidateQueries({ queryKey: ['me'] });
      router.push(`/shop/${(r as { business_id: string }).business_id}`);
    },
  });
  const decline = useMutation({
    mutationFn: async (id: string) => {
      const r = await auth.client.POST('/v1/invitations/{invitation_id}/decline', { params: { path: { invitation_id: id } } });
      if (!r.response.ok) unwrap(r);
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['me', 'invitations'] }),
  });

  return (
    <div className="space-y-8">
      <h1 className="text-2xl font-bold">{t('shop.listTitle')}</h1>
      <ClaimsBanner />
      {accept.isError ? <Alert kind="error">{t(messageFor(accept.error).key)}</Alert> : null}

      {(invites.data ?? []).length > 0 ? (
        <section aria-labelledby="inv-h" className="space-y-3">
          <h2 id="inv-h" className="text-lg font-semibold">{t('shop.invitations.title')}</h2>
          <ul className="space-y-2">
            {invites.data!.map((i) => (
              <li key={i.id} className="space-y-2 rounded-lg border border-gold-500 bg-gold-50 p-3">
                <p>{t('shop.invitations.from', { name: i.business_name ?? '', role: t(`shop.roles.${i.role}`) })}</p>
                <div className="flex gap-2">
                  <Button loading={accept.isPending && accept.variables === i.id} onClick={() => accept.mutate(i.id)}>{t('shop.invitations.accept')}</Button>
                  <Button variant="secondary" onClick={() => decline.mutate(i.id)}>{t('shop.invitations.decline')}</Button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section className="space-y-3">
        {shops.isError ? <Alert kind="error">{t('errors.generic')}</Alert> : null}
        {shops.isSuccess && shops.data.length === 0 ? <p className="text-gray-600">{t('shop.empty')}</p> : null}
        <ul className="space-y-2">
          {(shops.data ?? []).map((s) => (
            <li key={s.id}>
              <Link href={`/shop/${s.id}`} className="flex min-h-14 items-center justify-between gap-3 rounded-lg border border-gray-200 bg-white p-3 hover:bg-gray-50">
                <span className="font-semibold">{s.name}</span>
                <span className="rounded-full bg-teal-50 px-2 py-0.5 text-xs text-teal-800">{t(`shop.roles.${s.role}`)}</span>
              </Link>
            </li>
          ))}
        </ul>
        <Link href="/shop/new" className="flex min-h-12 items-center justify-center rounded-lg bg-teal-600 font-semibold text-white">{t('shop.create')}</Link>
      </section>
    </div>
  );
}
