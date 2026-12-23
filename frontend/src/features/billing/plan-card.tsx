'use client';

import type { components } from '@rekebo/api-client';
import { useTranslations } from 'next-intl';
import type { ReactNode } from 'react';
import { money } from '@/features/quotes/lib';

export type Plan = components['schemas']['PlanOut'];

const CAPS = [['quotes.monthly_limit', 'quotes'], ['catalog.items_max', 'items'], ['staff.members_max', 'staff']] as const;

export function PlanCard({ plan, children }: { plan: Plan; children?: ReactNode }) {
  const tt = useTranslations('billing');
  return (
    <article className="space-y-2 rounded-lg border border-gray-200 p-4">
      <h3 className="text-lg font-bold">{tt(`plan.${plan.code}` as never)}</h3>
      <p className="font-semibold">{plan.price > 0 ? tt('perMonth', { price: money(plan.price, plan.currency) }) : tt('noCharge')}</p>
      <ul className="list-disc pl-5 text-sm text-gray-700">
        {CAPS.map(([cap, key]) => (typeof plan.capabilities[cap] === 'number' ? <li key={cap}>{tt(`cap.${key}`, { n: plan.capabilities[cap] as number })}</li> : null))}
        {plan.capabilities['shop.subdomain'] === true ? <li>{tt('cap.subdomain')}</li> : null}
      </ul>
      {children}
    </article>
  );
}
