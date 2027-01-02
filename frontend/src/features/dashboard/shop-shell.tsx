'use client';

import { unwrap } from '@rekebo/api-client';
import { useQuery } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useParams, usePathname } from 'next/navigation';
import type { ReactNode } from 'react';
import { LoadingState } from '@/components/ui/states';
import { Alert } from '@/components/ui/alert';
import { RequireAuth } from '@/features/account/require-auth';
import { useUnreadMessages } from '@/features/conversations/inbox';
import { useAuthManager } from '@/features/auth/auth-provider';
import { useSocialEnabled } from '@/features/social/api';

export const canManageCatalogue = (role: string | null | undefined) => role === 'owner' || role === 'manager';

export function useShop(id: string) {
  const auth = useAuthManager();
  return useQuery({
    queryKey: ['biz', id],
    queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}', { params: { path: { business_id: id } } })),
    retry: false,
  });
}

/** Dashboard frame for one shop: sign-in gate, header and section tabs (role-aware). */
export function ShopShell({ children }: { children: ReactNode }) {
  const id = useParams<{ id: string }>()?.id ?? '';
  return (
    <RequireAuth next={`/shop/${id}`}>
      <ShopFrame id={id}>{children}</ShopFrame>
    </RequireAuth>
  );
}

function ShopFrame({ id, children }: { id: string; children: ReactNode }) {
  const t = useTranslations();
  const path = usePathname() ?? '';
  const shop = useShop(id);
  const social = useSocialEnabled();
  const unread = useUnreadMessages({ kind: 'shop', businessId: id });
  if (shop.isError) return <main className="rk-page"><Alert kind="error">{t('duka.notFoundBody')}</Alert><Link href="/shop" className="underline">{t('shop.all')}</Link></main>;
  if (!shop.data) return <div className="rk-page"><LoadingState label="…" /></div>;
  const b = shop.data;
  const manage = canManageCatalogue(b.my_role);
  const tabs = [
    { key: 'overview', href: `/shop/${id}`, show: true },
    { key: 'messages', href: `/shop/${id}/messages`, show: !!b.my_role },
    { key: 'requests', href: `/shop/${id}/requests`, show: !!b.my_role },
    { key: 'quotes', href: `/shop/${id}/quotes`, show: !!b.my_role },
    { key: 'repairs', href: `/shop/${id}/repairs`, show: !!b.my_role },
    { key: 'devices', href: `/shop/${id}/devices`, show: !!b.my_role },
    { key: 'arrivals', href: `/shop/${id}/arrivals`, show: social && !!b.my_role },
    { key: 'posts', href: `/shop/${id}/posts`, show: social && !!b.my_role },
    { key: 'community', href: `/shop/${id}/community`, show: social && !!b.my_role },
    { key: 'reviews', href: `/shop/${id}/reviews`, show: !!b.my_role },
    { key: 'disputes', href: `/shop/${id}/disputes`, show: manage },
    { key: 'summary', href: `/shop/${id}/summary`, show: manage },
    { key: 'walkIn', href: `/shop/${id}/walk-in`, show: !!b.my_role },
    { key: 'findParts', href: `/shop/${id}/parts`, show: !!b.my_role && b.my_role !== 'cashier' },
    { key: 'partOrders', href: `/shop/${id}/part-orders`, show: !!b.my_role && b.my_role !== 'cashier' },
    { key: 'partAsks', href: `/shop/${id}/part-asks`, show: manage },
    { key: 'supplier', href: `/shop/${id}/supplier`, show: manage },
    { key: 'sell', href: `/shop/${id}/sell`, show: !!b.my_role && b.my_role !== 'cashier' },
    { key: 'tradeIns', href: `/shop/${id}/trade-ins`, show: !!b.my_role && b.my_role !== 'cashier' },
    { key: 'fleet', href: `/shop/${id}/fleet`, show: !!b.my_role && b.my_role !== 'cashier' },
    { key: 'catalogue', href: `/shop/${id}/catalogue`, show: manage },
    { key: 'verification', href: `/shop/${id}/verification`, show: manage },
    { key: 'payouts', href: `/shop/${id}/payouts`, show: manage },
    { key: 'billing', href: `/shop/${id}/billing`, show: manage },
  ].filter((x) => x.show);
  return (
    <div className="mx-auto max-w-2xl">
      <header className="space-y-1 px-6 pt-6">
        <Link href="/shop" className="text-sm text-[var(--accent)] underline">{t('shop.all')}</Link>
        <h1 className="rk-title">{b.name}</h1>
        <p className="text-sm text-[var(--text-muted)]">{b.my_role ? t(`shop.roles.${b.my_role}`) : null} · {t(`duka.tier.${b.verification_tier}`)}</p>
      </header>
      {tabs.length > 1 ? (
        <nav aria-label={t('dashboard.sections')} className="flex gap-1 overflow-x-auto px-4 pt-3">
          {tabs.map((x) => {
            const active = x.key === 'overview' ? path === x.href : path.startsWith(x.href);
            return <Link key={x.key} href={x.href} aria-current={active ? 'page' : undefined} className={`flex min-h-12 shrink-0 items-center rounded-2xl px-4 text-sm font-medium ${active ? 'bg-teal-600 text-white' : 'bg-[var(--muted)] text-gray-800'}`}>{t(`dashboard.tabs.${x.key}`)}{x.key === 'messages' && unread > 0 ? <span className="ml-1 rounded-full bg-gold-500 px-1.5 text-xs font-bold text-gray-900">{unread}</span> : null}</Link>;
          })}
        </nav>
      ) : null}
      {children}
    </div>
  );
}
