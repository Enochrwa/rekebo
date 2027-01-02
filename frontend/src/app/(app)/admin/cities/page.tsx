'use client';

import { useTranslations } from 'next-intl';
import { CityDashboard } from '@/features/ops/cities';

export default function Page() {
  const t = useTranslations();
  return (
    <main className="space-y-4 p-4 pb-16">
      <h1 className="rk-title">{t('admin.nav.cities')}</h1>
      <CityDashboard />
    </main>
  );
}
