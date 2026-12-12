'use client';

import { useTranslations } from 'next-intl';
import { RequireAuth } from '@/features/account/require-auth';
import { ClaimsList } from '@/features/claims/claims';

export default function ClaimsPage() {
  const t = useTranslations();
  return (
    <RequireAuth next="/me/claims">
      <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
        <h1 className="text-2xl font-bold">{t('claims.title')}</h1>
        <p className="text-gray-700">{t('claims.intro')}</p>
        <ClaimsList />
      </main>
    </RequireAuth>
  );
}
