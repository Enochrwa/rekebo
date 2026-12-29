'use client';

import { ListingCheki } from '@/features/cheki/customer';
import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery } from '@tanstack/react-query';
import Link from 'next/link';
import { useLocale, useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager, useAuthState } from '@/features/auth/auth-provider';
import { Problem } from '@/features/parts/common';
import { money } from '@/features/quotes/lib';
import { pickVariant } from '@/lib/format';
import { publicClient } from '@/lib/public-client';
import { ChecksTable, field, fieldLabel, GradePair, type T } from './common';

const REASONS = ['not_as_described', 'suspected_stolen', 'scam', 'already_sold', 'other'] as const;

export function ListingDetail({ id }: { id: string }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const signedIn = useAuthState().status === 'authenticated';
  const [reason, setReason] = useState<(typeof REASONS)[number]>('not_as_described');
  const listing = useQuery({
    queryKey: ['market', 'listing', id, lang],
    retry: false,
    queryFn: async () => unwrap(await publicClient().GET('/v1/public/listings/{listing_id}', { params: { path: { listing_id: id }, query: { lang } } })),
  });
  const report = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/listings/{listing_id}/reports', { params: { path: { listing_id: id } }, body: { reason } })),
  });
  const l = listing.data;
  const phone = l?.shop?.contact_phone;
  const chat = l?.shop?.whatsapp_phone;
  return (
    <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
      <Link href="/marketplace" className="text-sm text-teal-700 underline">{t('market.browse')}</Link>
      <Problem error={listing.error} />
      {l ? (
        <>
          <ul className="flex snap-x gap-2 overflow-x-auto">
            {l.photos.map((p) => <li key={p.id} className="w-full shrink-0 snap-start"><img src={pickVariant(p.variants, ['w960', 'w480'])?.url} alt={l.title} className="w-full rounded-lg object-cover" /></li>)}
          </ul>
          <div>
            <h1 className="text-2xl font-bold">{l.title}</h1>
            <p className="text-sm text-gray-600">{[l.category_name, l.model_name].filter(Boolean).join(', ')}</p>
            <p className="text-2xl font-bold">{money(l.price, l.currency)}</p>
            <p className="text-sm">{l.warranty_days ? t('market.warranty', { days: l.warranty_days }) : t('market.noWarranty')}</p>
          </div>
          <Link href={`/me/trade-ins/new?listing=${l.id}`} className="flex min-h-12 items-center justify-center rounded-lg border border-gray-300 font-semibold">{t('tradeIn.upgrade')}</Link>
          <GradePair listing={l} />
          <ListingCheki listingId={l.id} />
          <ChecksTable listing={l} />
          {l.defects ? <section><h2 className="font-semibold">{t('market.defects')}</h2><p className="text-sm">{l.defects}</p></section> : null}
          {l.parts_replaced ? <section><h2 className="font-semibold">{t('market.partsReplaced')}</h2><p className="text-sm">{l.parts_replaced}</p></section> : null}
          {l.description ? <section><h2 className="font-semibold">{t('market.about')}</h2><p className="whitespace-pre-line text-sm">{l.description}</p></section> : null}
          {l.passport_code ? <Link href={`/p/${l.passport_code}`} prefetch={false} className="block text-teal-700 underline">{t('market.passport')}</Link> : null}
          {l.shop ? (
            <section className="space-y-2 rounded-lg border border-gray-200 p-3">
              <p><Link href={`/${l.shop.slug}`} prefetch={false} className="font-semibold underline">{l.shop.name}</Link></p>
              <p className="text-sm text-gray-600">{t(`duka.tier.${l.shop.verification_tier}`)}{l.shop.area_name ? `, ${l.shop.area_name}` : ''}</p>
              {phone ? <a href={`tel:${phone}`} className="flex min-h-12 items-center justify-center rounded-lg bg-teal-600 font-semibold text-white">{t('market.call')}</a> : null}
              {chat ? <a href={`https://wa.me/${chat.replace('+', '')}`} rel="noreferrer" target="_blank" className="flex min-h-12 items-center justify-center rounded-lg border border-gray-300 font-semibold">{t('market.whatsapp')}</a> : null}
              <p className="text-sm">{t('market.safety')}</p>
            </section>
          ) : null}
          {report.isSuccess ? <Alert kind="success">{t('market.reported')}</Alert> : signedIn ? (
            <div className="space-y-2">
              <label className={fieldLabel}>{t('market.report')}
                <select className={field} value={reason} onChange={(e) => setReason(e.target.value as typeof reason)}>
                  {REASONS.map((r) => <option key={r} value={r}>{t(`market.reason.${r}`)}</option>)}
                </select>
              </label>
              <Problem error={report.error} />
              <Button variant="ghost" loading={report.isPending} onClick={() => report.mutate()}>{t('market.report')}</Button>
            </div>
          ) : <p className="text-sm text-gray-600">{t('market.signInToReport')}</p>}
        </>
      ) : null}
    </main>
  );
}
