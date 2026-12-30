'use client';

import { useTranslations } from 'next-intl';
import { SautiDashboard } from '@/features/ops/sauti';

export default function Page() {
  const t = useTranslations();
  return (
    <main className="space-y-4 p-4 pb-16">
      <h1 className="text-2xl font-bold">{t('admin.nav.sauti')}</h1>
      <SautiDashboard />
    </main>
  );
}
