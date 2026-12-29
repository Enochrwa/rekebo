'use client';

import { useTranslations } from 'next-intl';
import { AdminCheki } from '@/features/cheki/admin';

export default function Page() {
  const t = useTranslations();
  return (
    <main className="space-y-4 p-4 pb-16">
      <h1 className="text-2xl font-bold">{t('admin.nav.cheki')}</h1>
      <AdminCheki />
    </main>
  );
}
