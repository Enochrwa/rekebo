'use client';

import { unwrap } from '@rekebo/api-client';
import { useQuery } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import Link from 'next/link';
import { Alert } from '@/components/ui/alert';
import { useAuthManager } from '@/features/auth/auth-provider';

export function AgentHome() {
  const t = useTranslations();
  const locale = useLocale();
  const auth = useAuthManager();
  const shops = useQuery({ queryKey: ['agent', 'shops'], queryFn: async () => unwrap(await auth.client.GET('/v1/agent/my-businesses')) });
  const fmt = (iso: string) => new Intl.DateTimeFormat(locale === 'rw' ? 'en' : locale, { dateStyle: 'medium' }).format(new Date(iso));
  return (
    <div className="space-y-4">
      <Link href="/agent/onboard" className="flex min-h-14 items-center justify-center rounded-lg bg-teal-600 text-lg font-semibold text-white">{t('agent.onboard.cta')}</Link>
      <Link href="/agent/earnings" className="flex min-h-12 items-center justify-center rounded-lg border border-gray-300 font-semibold">{t('payouts.mine')}</Link>
      {shops.isError ? <Alert kind="error">{t('errors.generic')}</Alert> : null}
      {shops.isSuccess && shops.data.length === 0 ? <p className="text-gray-700">{t('agent.empty')}</p> : null}
      <ul className="space-y-2">
        {(shops.data ?? []).map((s) => (
          <li key={s.business_id}>
            <Link href={`/agent/${s.business_id}`} className="block space-y-1 rounded-lg border border-gray-200 bg-white p-3">
              <span className="flex items-center justify-between gap-2"><span className="font-semibold">{s.name}</span><span className="rounded-full bg-teal-50 px-2 py-0.5 text-xs">{t(`duka.tier.${s.tier}`)}</span></span>
              <span className="block text-sm text-gray-700">{t(`agent.claim.${s.claim_status}`)} · {s.owner_phone_masked}</span>
              {s.claim_status === 'pending_claim' ? <span className="block text-xs text-gray-500">{t('agent.claim.expires', { date: fmt(s.claim_expires_at) })}</span> : null}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
