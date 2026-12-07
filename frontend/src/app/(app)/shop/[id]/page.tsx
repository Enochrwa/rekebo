'use client';

import { unwrap } from '@rekebo/api-client';
import { useQuery } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { RequireAuth } from '@/features/account/require-auth';
import { useAuthManager } from '@/features/auth/auth-provider';
import { shopUrl, whatsappShare } from '@/features/shop/share';
import { SlugChange } from '@/features/shop/slug-change';
import { Team } from '@/features/shop/team';
import { siteUrl } from '@/lib/env';

function ShopHome({ id }: { id: string }) {
  const t = useTranslations();
  const auth = useAuthManager();
  const router = useRouter();
  const shop = useQuery({
    queryKey: ['biz', id],
    queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}', { params: { path: { business_id: id } } })),
    retry: false,
  });
  if (shop.isError) return <main className="mx-auto max-w-md space-y-4 p-6"><Alert kind="error">{t('duka.notFoundBody')}</Alert><Link href="/shop" className="underline">{t('shop.all')}</Link></main>;
  if (!shop.data) return <div role="status" aria-busy="true" className="p-6 text-gray-600">…</div>;
  const b = shop.data;
  const url = shopUrl(siteUrl(), b.slug);
  return (
    <main className="mx-auto max-w-md space-y-8 p-6 pb-16">
      <header className="space-y-1">
        <Link href="/shop" className="text-sm text-teal-700 underline">{t('shop.all')}</Link>
        <h1 className="text-2xl font-bold">{b.name}</h1>
        <p className="text-sm text-gray-600">{b.my_role ? t(`shop.roles.${b.my_role}`) : null}</p>
      </header>
      <section aria-labelledby="share-h" className="space-y-3">
        <h2 id="share-h" className="text-lg font-semibold">{t('shop.share.title')}</h2>
        <p className="break-all rounded-lg bg-gray-50 p-3 font-mono">{url}</p>
        <a href={whatsappShare(t('wizard.done.shareText', { name: b.name, url }))} rel="noopener" className="flex min-h-12 items-center justify-center rounded-lg bg-leaf-700 font-semibold text-white">{t('wizard.done.whatsapp')}</a>
        <Link href={`/${b.slug}`} className="flex min-h-12 items-center justify-center rounded-lg border border-gray-300 font-semibold">{t('shop.view')}</Link>
        <Button variant="secondary" onClick={() => void navigator.clipboard?.writeText(url)}>{t('wizard.done.copy')}</Button>
      </section>
      {b.slug_change_allowed ? <SlugChange businessId={id} current={b.slug} /> : null}
      {b.my_role ? <Team businessId={id} myRole={b.my_role} onLeft={() => router.replace('/shop')} /> : null}
    </main>
  );
}

export default function ShopPage() {
  const id = useParams<{ id: string }>()?.id ?? '';
  return (
    <RequireAuth next={`/shop/${id}`}>
      <ShopHome id={id} />
    </RequireAuth>
  );
}
