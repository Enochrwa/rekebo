'use client';

import { unwrap } from '@rekebo/api-client';
import { useQuery } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { PlanCard } from '@/features/billing/plan-card';
import { publicClient } from '@/lib/public-client';

export default function Page() {
  const tt = useTranslations('billing');
  const tr = useTranslations();
  const plans = useQuery({ queryKey: ['plans'], queryFn: async () => unwrap(await publicClient().GET('/v1/plans')) });
  return (
    <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
      <h1 className="text-2xl font-bold">{tt('plansTitle')}</h1>
      <p className="text-gray-700">{tt('plansIntro')}</p>
      {plans.data?.map((p) => <PlanCard key={p.code} plan={p} />)}
      <Link href="/shop" className="inline-flex min-h-12 items-center font-semibold text-teal-800 underline">{tr('shop.all')}</Link>
    </main>
  );
}
