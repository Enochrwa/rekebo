'use client';

import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import type { ReactNode } from 'react';
import { Alert } from '@/components/ui/alert';
import { RequireAuth } from '@/features/account/require-auth';
import { useAuthState } from '@/features/auth/auth-provider';
import { MfaGate } from '@/features/auth/mfa';
import { can, isStaff, type Permission } from '@/lib/permissions';

const SECTIONS: { key: string; href: string; perm: Permission }[] = [
  { key: 'home', href: '/admin', perm: 'stats.read' },
  { key: 'queue', href: '/admin/queue', perm: 'verification.review' },
  { key: 'shops', href: '/admin/shops', perm: 'business.moderate' },
  { key: 'reports', href: '/admin/reports', perm: 'business.moderate' },
  { key: 'disputes', href: '/admin/disputes', perm: 'business.moderate' },
  { key: 'technicians', href: '/admin/technicians', perm: 'business.moderate' },
  { key: 'audit', href: '/admin/audit', perm: 'audit.read' },
  { key: 'roles', href: '/admin/roles', perm: 'roles.manage' },
  { key: 'kits', href: '/admin/kits', perm: 'qr_kits.manage' },
  { key: 'models', href: '/admin/models', perm: 'models.curate' },
  { key: 'billing', href: '/admin/billing', perm: 'billing.manage' },
  { key: 'commission', href: '/admin/commission', perm: 'billing.manage' },
  { key: 'suppliers', href: '/admin/suppliers', perm: 'suppliers.manage' },
  { key: 'fleet', href: '/admin/fleet', perm: 'business.moderate' },
  { key: 'cities', href: '/admin/cities', perm: 'stats.read' },
  { key: 'payouts', href: '/admin/payouts', perm: 'agent_payouts.manage' },
  { key: 'cheki', href: '/admin/cheki', perm: 'inspectors.manage' },
  { key: 'listings', href: '/admin/listings', perm: 'business.moderate' },
  { key: 'posts', href: '/admin/posts', perm: 'business.moderate' },
  { key: 'community', href: '/admin/community', perm: 'business.moderate' },
  { key: 'passport', href: '/admin/passport', perm: 'stats.read' },
  { key: 'sauti', href: '/admin/sauti', perm: 'stats.read' },
  { key: 'gate', href: '/admin/gate', perm: 'business.moderate' },
];

/** Platform roles come from GET /v1/me (`roles`). The UI only hides what the API would refuse (403). */
export function AdminShell({ children }: { children: ReactNode }) {
  return (
    <RequireAuth next="/admin">
      <AdminFrame>{children}</AdminFrame>
    </RequireAuth>
  );
}

function AdminFrame({ children }: { children: ReactNode }) {
  const t = useTranslations();
  const { user } = useAuthState();
  const path = usePathname() ?? '';
  if (!isStaff(user?.roles)) return <main className="rk-page"><Alert kind="error">{t('admin.forbidden')}</Alert></main>;
  const items = SECTIONS.filter((s) => can(user?.roles, s.perm));
  return (
    <div className="mx-auto max-w-4xl">
      <nav aria-label={t('admin.title')} className="flex gap-1 overflow-x-auto px-4 pt-3">
        {items.map((s) => {
          const active = s.href === '/admin' ? path === s.href : path.startsWith(s.href);
          return <Link key={s.key} href={s.href} aria-current={active ? 'page' : undefined} className={`flex min-h-12 shrink-0 items-center rounded-2xl px-4 text-sm font-medium ${active ? 'bg-teal-600 text-white' : 'bg-gray-100 text-gray-800'}`}>{t(`admin.nav.${s.key}`)}</Link>;
        })}
      </nav>
      <MfaGate>{children}</MfaGate>
    </div>
  );
}
