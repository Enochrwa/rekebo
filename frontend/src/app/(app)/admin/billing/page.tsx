'use client';

import { useTranslations } from 'next-intl';
import { AdminBilling } from '@/features/billing/admin-billing';

export default function Page() {
  const t = useTranslations();
  return (
    <main className="space-y-4 p-4 pb-16">
      <h1 className="text-2xl font-bold">{t('admin.nav.billing')}</h1>
      <AdminBilling />
    </main>
  );
}
