'use client';

import { unwrap } from '@rekebo/api-client';
import { useQuery } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { Alert } from '@/components/ui/alert';
import { useAuthManager } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';

export function AdminStats() {
  const t = useTranslations();
  const auth = useAuthManager();
  const stats = useQuery({ queryKey: ['admin', 'stats'], retry: false, queryFn: async () => unwrap(await auth.client.GET('/v1/admin/stats')) });
  if (stats.isError) return <Alert kind="error">{t(problemRef(stats.error).key)}</Alert>;
  if (!stats.data) return <p role="status" className="text-gray-600">…</p>;
  const s = stats.data;
  const tile = (label: string, value: number, href?: string) => {
    const inner = (<><span className="text-3xl font-bold">{value}</span><span className="text-sm text-gray-700">{label}</span></>);
    return <li key={label}>{href ? <Link href={href} className="flex min-h-24 flex-col justify-between rounded-lg border border-gray-200 bg-white p-3 hover:bg-gray-50">{inner}</Link> : <div className="flex min-h-24 flex-col justify-between rounded-lg border border-gray-200 bg-white p-3">{inner}</div>}</li>;
  };
  return (
    <div className="space-y-6">
      <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {tile(t('admin.stats.shops'), s.businesses_total)}
        {tile(t('admin.stats.queue'), s.verification_queue, '/admin/queue')}
        {tile(t('admin.stats.qa'), s.qa_pending, '/admin/queue?qa=1')}
        {tile(t('admin.stats.items'), s.items_live)}
        {tile(t('admin.stats.kitsAvailable'), s.kits_available, '/admin/kits')}
        {tile(t('admin.stats.kitsAssigned'), s.kits_assigned)}
      </ul>
      <section aria-labelledby="tiers-h" className="space-y-2">
        <h2 id="tiers-h" className="text-lg font-semibold">{t('admin.stats.byTier')}</h2>
        <ul className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {['none', 'basic', 'verified', 'trusted'].map((k) => <li key={k} className="rounded-lg bg-gray-50 p-3"><span className="block text-2xl font-bold">{s.businesses_by_tier[k] ?? 0}</span><span className="text-sm text-gray-700">{t(`duka.tier.${k}`)}</span></li>)}
        </ul>
      </section>
    </div>
  );
}
