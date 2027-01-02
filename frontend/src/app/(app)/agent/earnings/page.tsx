'use client';

import { useTranslations } from 'next-intl';
import { MyEarnings } from '@/features/ops/payouts';

export default function Page() {
  const t = useTranslations();
  return (
    <main className="space-y-4 p-4 pb-16">
      <h1 className="rk-title">{t('payouts.mine')}</h1>
      <MyEarnings />
    </main>
  );
}
