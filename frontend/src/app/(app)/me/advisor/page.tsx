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
      <main className="rk-page">
        <h1 className="rk-title">{t('title')}</h1>
        <Suspense>
          <ForDevice />
        </Suspense>
      </main>
    </RequireAuth>
  );
}
