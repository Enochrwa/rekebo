'use client';

import { useTranslations } from 'next-intl';
import { useSearchParams } from 'next/navigation';
import { Suspense } from 'react';
import { RequireAuth } from '@/features/account/require-auth';
import { Advisor } from '@/features/advisor/advisor';

function ForDevice() {
  const device = useSearchParams()?.get('device');
  return <Advisor {...(device ? { deviceId: device } : {})} />;
}

export default function Page() {
  const t = useTranslations('advisor');
  return (
    <RequireAuth next="/me/advisor">
      <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
        <h1 className="text-2xl font-bold">{t('title')}</h1>
        <Suspense>
          <ForDevice />
        </Suspense>
      </main>
    </RequireAuth>
  );
}
