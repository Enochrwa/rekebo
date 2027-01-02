'use client';

import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useState } from 'react';
import { Icon, type IconName } from '@/components/ui/icon';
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
  if (social) entries.push({ key: 'feed', href: '/me/feed' }, { key: 'arrivals', href: '/arrivals' }, { key: 'stories', href: '/stories' }, { key: 'community', href: '/me/community' });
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

const ICONS: Record<string, IconName> = {
  home: 'home', find: 'find', market: 'market', request: 'request', signIn: 'person', stories: 'repairs', community: 'messages', feed: 'feed', requests: 'feed', repairs: 'repairs',
  devices: 'devices', messages: 'messages', fleet: 'shop', cheki: 'find', shops: 'shop', claims: 'shop', agent: 'pin', admin: 'person', notices: 'bell', account: 'person',
};
/** What sits within thumb reach; everything else is one tap away under "More". */
const TABS_SIGNED_IN = ['find', 'repairs', 'messages'];
const TABS_ANONYMOUS = ['find', 'request', 'market', 'signIn'];
const TOP_SIGNED_IN = ['find', 'request', 'requests', 'repairs', 'messages'];

type Entry = { key: string; href: string; badge?: number };

export function AppNav() {
  const t = useTranslations();
  const { status, user } = useAuthState();
  const path = usePathname() ?? '';
  const claims = useClaims();
  const unread = useUnreadCount();
  const messages = useUnreadMessages({ kind: 'customer' });
  const social = useSocialEnabled();
  const authed = status === 'authenticated';
  const entries: Entry[] = navEntries(user?.roles ?? null, authed, claims.data?.length ?? 0, unread, messages, social);
  // The menu closes by itself when the page changes: it remembers where it was opened.
  const [openAt, setOpenAt] = useState<string | null>(null);
  const open = openAt === path;

  const pick = (keys: string[]) => keys.flatMap((k) => entries.filter((e) => e.key === k));
  const tabKeys = authed ? TABS_SIGNED_IN : TABS_ANONYMOUS;
  const tabs: Entry[] = [{ key: 'home', href: '/' }, ...pick(tabKeys)];
  // Alerts already sit behind the bell in the top bar.
  const inMore = authed ? entries.filter((e) => !tabKeys.includes(e.key) && e.key !== 'notices') : [];
  const top = authed ? pick(TOP_SIGNED_IN) : entries;
  const topMore = authed ? entries.filter((e) => !TOP_SIGNED_IN.includes(e.key)) : [];
  const moreBadge = (list: Entry[]) => list.reduce((n, e) => n + (e.badge ?? 0), 0);

  const active = (href: string) => (href === '/' ? path === '/' : path === href || path.startsWith(`${href}/`));
  const count = (n: number) => (n > 0 ? <span className="rk-count">{n}</span> : null);
  const menuLinks = (list: Entry[]) => (
    <ul className="grid gap-1 sm:grid-cols-2">
      {list.map((e) => (
        <li key={e.key}>
          <Link href={e.href} aria-current={active(e.href) ? 'page' : undefined} onClick={() => setOpenAt(null)} className="rk-menu-link">
            <Icon name={ICONS[e.key] ?? 'next'} />
            <span className="flex-1">{t(`nav.${e.key}`)}</span>
            {count(e.badge ?? 0)}
          </Link>
        </li>
      ))}
    </ul>
  );
  const moreButton = (list: Entry[], className: string, icon: boolean) => (
    <button type="button" aria-expanded={open} onClick={() => setOpenAt(open ? null : path)} className={className}>
      {icon ? <Icon name="more" /> : null}
      <span>{t('nav.more')}</span>
      {count(moreBadge(list))}
    </button>
  );

  return (
    <div onKeyDown={(e) => { if (e.key === 'Escape') setOpenAt(null); }}>
      <header className="rk-topbar">
        <nav aria-label={t('nav.main')} className="mx-auto hidden max-w-5xl items-center gap-1 px-4 md:flex">
          <Link href="/" className="rk-title mr-3 py-3 !text-xl">{t('app.name')}</Link>
          {top.map((e) => (
            <Link key={e.key} href={e.href} aria-current={active(e.href) ? 'page' : undefined} className="rk-menu-link text-sm">
              {t(`nav.${e.key}`)}
              {count(e.badge ?? 0)}
            </Link>
          ))}
          {topMore.length ? <span className="ml-auto">{moreButton(topMore, 'rk-menu-link text-sm', false)}</span> : null}
        </nav>
        {open && topMore.length ? <div className="mx-auto hidden max-w-5xl px-4 pb-3 md:block">{menuLinks(topMore)}</div> : null}
        <div className="flex items-center justify-between px-4 md:hidden">
          <Link href="/" className="rk-title py-3 !text-xl">{t('app.name')}</Link>
          {authed ? (
            <Link href="/me/notifications" aria-label={t('nav.notices')} className="relative grid size-12 place-items-center">
              <Icon name="bell" />
              {unread > 0 ? <span className="rk-count absolute right-0 top-1">{unread}</span> : null}
            </Link>
          ) : null}
        </div>
      </header>

      <nav aria-label={t('nav.main')} className="rk-tabbar md:hidden">
        {open && inMore.length ? <div className="max-h-[60dvh] overflow-y-auto border-b border-gray-200 p-3">{menuLinks(inMore)}</div> : null}
        <ul className="grid grid-flow-col auto-cols-fr">
          {tabs.map((e) => (
            <li key={e.key}>
              <Link href={e.href} aria-current={active(e.href) ? 'page' : undefined} className="rk-tab">
                <Icon name={ICONS[e.key] ?? 'next'} />
                <span>{t(`nav.${e.key}`)}</span>
                {e.badge ? <span className="rk-count absolute right-2 top-1">{e.badge}</span> : null}
              </Link>
            </li>
          ))}
          {inMore.length ? <li>{moreButton(inMore, 'rk-tab w-full', true)}</li> : null}
        </ul>
      </nav>
    </div>
  );
}
