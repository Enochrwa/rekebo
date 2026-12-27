'use client';

import { useRouter, useSearchParams } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { Suspense } from 'react';
import { RequireAuth } from '@/features/account/require-auth';
import { StartTradeIn } from '@/features/tradein/owner';

function New() {
  const t = useTranslations('tradeIn');
  const router = useRouter();
  const params = useSearchParams();
  const device = params?.get('device') ?? undefined;
  const listing = params?.get('listing') ?? undefined;
  const next = `/me/trade-ins/new${params?.toString() ? `?${params.toString()}` : ''}`;
  return (
    <RequireAuth next={next}>
      <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
        <h1 className="text-2xl font-bold">{t('send')}</h1>
        <StartTradeIn {...(device ? { deviceId: device } : {})} {...(listing ? { listingId: listing } : {})} onSent={(id) => router.push(`/me/trade-ins/${id}`)} />
      </main>
    </RequireAuth>
  );
}

export default function Page() {
  return <Suspense><New /></Suspense>;
}
