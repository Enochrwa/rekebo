'use client';

import { useTranslations } from 'next-intl';
import { AdminSuppliers } from '@/features/parts/admin-suppliers';

export default function Page() {
  const t = useTranslations();
  return (
    <main className="space-y-4 p-4 pb-16">
      <h1 className="text-2xl font-bold">{t('admin.nav.suppliers')}</h1>
      <AdminSuppliers />
    </main>
  );
}
