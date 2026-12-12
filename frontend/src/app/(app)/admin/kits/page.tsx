'use client';

import { useTranslations } from 'next-intl';
import { KitBatches } from '@/features/admin/kits';

export default function Page() {
  const t = useTranslations();
  return (
    <main className="space-y-4 p-4 pb-16">
      <h1 className="text-2xl font-bold">{t('admin.nav.kits')}</h1>
      <KitBatches />
    </main>
  );
}
