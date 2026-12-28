'use client';

import { useTranslations } from 'next-intl';
import { AdminFleet } from '@/features/fleet/admin';

export default function Page() {
  const t = useTranslations();
  return (
    <main className="space-y-4 p-4 pb-16">
      <h1 className="text-2xl font-bold">{t('admin.nav.fleet')}</h1>
      <AdminFleet />
    </main>
  );
}
