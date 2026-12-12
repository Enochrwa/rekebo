'use client';

import { useTranslations } from 'next-intl';
import { RolesManager } from '@/features/admin/roles';

export default function Page() {
  const t = useTranslations();
  return (
    <main className="space-y-4 p-4 pb-16">
      <h1 className="text-2xl font-bold">{t('admin.nav.roles')}</h1>
      <RolesManager />
    </main>
  );
}
