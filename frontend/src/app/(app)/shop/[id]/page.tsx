'use client';

import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { Button } from '@/components/ui/button';
import { canManageCatalogue, useShop } from '@/features/dashboard/shop-shell';
import { shopUrl, whatsappShare } from '@/features/shop/share';
import { SlugChange } from '@/features/shop/slug-change';
import { Endorsements } from '@/features/shop/endorsements';
import { Team } from '@/features/shop/team';
import { siteUrl } from '@/lib/env';
import { ClaimsBanner } from '@/features/claims/claims';
import { ShopHome } from '@/features/dashboard/shop-home';

export default function ShopPage() {
  const id = useParams<{ id: string }>()?.id ?? '';
  const t = useTranslations();
  const router = useRouter();
  const shop = useShop(id);
  const b = shop.data;
  if (!b) return null;
  const url = shopUrl(siteUrl(), b.slug);
  return (
    <main className="space-y-8 p-6 pb-16">
      <ClaimsBanner />
      {b.my_role ? <ShopHome businessId={id} manager={canManageCatalogue(b.my_role)} /> : null}
      {canManageCatalogue(b.my_role) ? (
        <section aria-labelledby="quick-h" className="grid grid-cols-2 gap-2">
          <h2 id="quick-h" className="sr-only">{t('dashboard.quick')}</h2>
          <Link href={`/shop/${id}/catalogue`} className="flex min-h-14 items-center justify-center rounded-lg bg-teal-600 px-2 text-center font-semibold text-white">{t('dashboard.tabs.catalogue')}</Link>
          <Link href={`/shop/${id}/verification`} className="flex min-h-14 items-center justify-center rounded-lg border border-gray-300 px-2 text-center font-semibold">{t('dashboard.tabs.verification')}</Link>
        </section>
      ) : null}
      <section aria-labelledby="share-h" className="space-y-3">
        <h2 id="share-h" className="text-lg font-semibold">{t('shop.share.title')}</h2>
        <p className="break-all rounded-lg bg-gray-50 p-3 font-mono">{url}</p>
        <a href={whatsappShare(t('wizard.done.shareText', { name: b.name, url }))} rel="noopener" className="flex min-h-12 items-center justify-center rounded-lg bg-leaf-700 font-semibold text-white">{t('wizard.done.whatsapp')}</a>
        <Link href={`/${b.slug}`} className="flex min-h-12 items-center justify-center rounded-lg border border-gray-300 font-semibold">{t('shop.view')}</Link>
        <Button variant="secondary" onClick={() => void navigator.clipboard?.writeText(url)}>{t('wizard.done.copy')}</Button>
      </section>
      {b.slug_change_allowed ? <SlugChange businessId={id} current={b.slug} /> : null}
      {b.my_role ? <Team businessId={id} myRole={b.my_role} onLeft={() => router.replace('/shop')} /> : null}
      {b.my_role === 'owner' || b.my_role === 'manager' ? <Endorsements businessId={id} /> : null}
    </main>
  );
}
