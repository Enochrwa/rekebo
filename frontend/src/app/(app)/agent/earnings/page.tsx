'use client';

import { useTranslations } from 'next-intl';
import { MyEarnings } from '@/features/ops/payouts';

export default function Page() {
  const t = useTranslations();
  return (
    <main className="space-y-4 p-4 pb-16">
      <h1 className="text-2xl font-bold">{t('payouts.mine')}</h1>
      <MyEarnings />
    </main>
  );
}
