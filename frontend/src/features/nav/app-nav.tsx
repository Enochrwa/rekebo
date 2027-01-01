'use client';

import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useClaims } from '@/features/claims/claims';
import { useUnreadMessages } from '@/features/conversations/inbox';
import { useUnreadCount } from '@/features/notifications/notices';
import { useSocialEnabled } from '@/features/social/api';
import { useAuthState } from '@/features/auth/auth-provider';
import { can, isAgent } from '@/lib/permissions';

export interface NavEntry { href: string; label: string; badge?: number }

/** Role-aware entries (pure, so it can be tested): everyone gets Find; the rest follow the session. */
export function navEntries(roles: readonly string[] | null, authed: boolean, claimCount: number, unread = 0, unreadMessages = 0, social = false): { key: string; href: string; badge?: number }[] {
  const entries: { key: string; href: string; badge?: number }[] = [{ key: 'find', href: '/find' }, { key: 'market', href: '/marketplace' }, { key: 'request', href: '/request' }];
  if (!authed) return [...entries, { key: 'signIn', href: '/login' }];
  if (social) entries.push({ key: 'feed', href: '/me/feed' }, { key: 'arrivals', href: '/arrivals' });
  entries.push({ key: 'requests', href: '/me/requests' });
  entries.push({ key: 'repairs', href: '/me/repairs' });
  entries.push({ key: 'devices', href: '/me/devices' });
  entries.push({ key: 'messages', href: '/me/messages', ...(unreadMessages > 0 ? { badge: unreadMessages } : {}) });
  entries.push({ key: 'fleet', href: '/fleet' });
  entries.push({ key: 'cheki', href: '/cheki' });
  entries.push({ key: 'shops', href: '/shop' });
  if (claimCount > 0) entries.push({ key: 'claims', href: '/me/claims', badge: claimCount });
  if (isAgent(roles)) entries.push({ key: 'agent', href: '/agent' });
  if (can(roles, 'stats.read') || can(roles, 'verification.review')) entries.push({ key: 'admin', href: '/admin' });
  entries.push({ key: 'notices', href: '/me/notifications', ...(unread > 0 ? { badge: unread } : {}) });
  entries.push({ key: 'account', href: '/account' });
  return entries;
}

export function AppNav() {
  const t = useTranslations();
  const { status, user } = useAuthState();
  const path = usePathname() ?? '';
  const claims = useClaims();
  const unread = useUnreadCount();
  const messages = useUnreadMessages({ kind: 'customer' });
  const social = useSocialEnabled();
  const entries = navEntries(user?.roles ?? null, status === 'authenticated', claims.data?.length ?? 0, unread, messages, social);
  return (
    <header className="border-b border-gray-200 bg-white">
      <nav aria-label={t('nav.main')} className={`mx-auto flex max-w-4xl items-center gap-1 px-2 ${entries.length > 4 ? 'overflow-x-auto' : 'flex-wrap'}`}>
        <Link href="/" className="order-1 shrink-0 px-2 py-3 font-bold text-teal-600 sm:order-none">{t('app.name')}</Link>
        {entries.length <= 4 ? <span aria-hidden className="order-3 basis-full sm:hidden" /> : null}
        {entries.map((e) => {
          const active = path === e.href || path.startsWith(`${e.href}/`);
          const place = entries.length > 4 ? '' : e.key === 'signIn' ? 'order-2 ml-auto sm:order-none sm:ml-0' : 'order-4 sm:order-none';
          return (
            <Link key={e.key} href={e.href} aria-current={active ? 'page' : undefined} className={`${place} flex min-h-12 shrink-0 items-center gap-1 rounded-lg px-2 text-sm font-medium sm:px-3 ${active ? 'bg-teal-50 text-teal-900' : 'text-gray-700 hover:bg-gray-50'}`}>
              {t(`nav.${e.key}`)}
              {e.badge ? <span className="rounded-full bg-gold-500 px-1.5 text-xs font-bold text-gray-900">{e.badge}</span> : null}
            </Link>
          );
        })}
      </nav>
    </header>
  );
}
