'use client';

import { unwrap } from '@rekebo/api-client';
import { useQuery } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { Badge } from '@/components/ui/badge';
import { ButtonLink } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Icon, type IconName } from '@/components/ui/icon';
import { Journey } from '@/components/ui/journey';
import { useAuthManager, useAuthState } from '@/features/auth/auth-provider';
import { apiLang } from '@/lib/public-client';
import Link from 'next/link';

const SHORTCUTS: { href: string; key: string; icon: IconName }[] = [
  { href: '/me/devices', key: 'devices', icon: 'devices' },
  { href: '/me/requests', key: 'requests', icon: 'feed' },
  { href: '/marketplace', key: 'market', icon: 'market' },
  { href: '/shop', key: 'shops', icon: 'shop' },
];

/** What needs the signed-in customer right now: one repair, one request, and their things. */
export function HomeNow() {
  const t = useTranslations();
  const locale = useLocale();
  const auth = useAuthManager();
  const signedIn = useAuthState().status === 'authenticated';
  const home = useQuery({
    queryKey: ['me', 'home'],
    enabled: signedIn,
    refetchInterval: 60_000,
    queryFn: async () => unwrap(await auth.client.GET('/v1/me/home', { params: { query: { lang: apiLang() } } })),
  });
  if (!signedIn) return null;
  const repair = home.data?.repair ?? null;
  const request = home.data?.request ?? null;
  const ready = repair?.status === 'ready';
  return (
    <>
      {repair || request ? (
        <section aria-labelledby="now-h" className="space-y-3">
          <h2 id="now-h" className="rk-section-title">{t('homePage.attention')}</h2>
          {repair ? (
            <Card strong={ready} className="space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <p className="rk-section-title">{repair.item}</p>
                  <p className="text-sm text-gray-600">{repair.shop.name}</p>
                </div>
                {repair.overdue ? <Badge tone="sun">{t('homePage.late')}</Badge> : null}
              </div>
              <Journey done={repair.step} total={repair.steps} />
              <div>
                <p className="font-semibold">{ready ? t('homePage.collect', { shop: repair.shop.name }) : t(`repairs.status.${repair.status}`)}</p>
                <p className="text-sm text-gray-600">
                  {t('homePage.step', { step: repair.step, total: repair.steps })}
                  {ready ? '' : `. ${t('homePage.readyBy', { date: new Intl.DateTimeFormat(locale, { day: 'numeric', month: 'long' }).format(new Date(repair.promised_ready_at)) })}`}
                </p>
              </div>
              <ButtonLink href={`/me/requests/${repair.request_id}`} className="w-full">{t('homePage.follow')}</ButtonLink>
              {(home.data?.repairs_active ?? 0) > 1 ? <Link href="/me/repairs" className="block py-2 text-center font-semibold underline">{t('homePage.moreRepairs', { count: home.data!.repairs_active })}</Link> : null}
            </Card>
          ) : null}
          {request ? (
            <Card className="space-y-3">
              <div>
                <p className="rk-section-title">{request.item}</p>
                <p className="text-sm text-gray-600">{request.quote_count === 0 ? t('homePage.waiting') : null}</p>
              </div>
              <ButtonLink href={`/me/requests/${request.request_id}`} variant={request.quote_count > 0 && !repair ? 'primary' : 'secondary'} className="w-full">
                {request.quote_count > 0 ? t('homePage.compare', { count: request.quote_count }) : t('homePage.open')}
              </ButtonLink>
              {(home.data?.requests_waiting ?? 0) > 1 ? <Link href="/me/requests" className="block py-2 text-center font-semibold underline">{t('homePage.moreRequests', { count: home.data!.requests_waiting })}</Link> : null}
            </Card>
          ) : null}
        </section>
      ) : null}
      <nav aria-label={t('homePage.shortcuts')}>
        <ul className="grid grid-cols-2 gap-3">
          {SHORTCUTS.map((s) => (
            <li key={s.key}>
              <Link href={s.href} className="rk-card rk-card-link flex min-h-24 flex-col justify-between gap-3 font-semibold">
                <Icon name={s.icon} size={28} />
                {t(`nav.${s.key}`)}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
    </>
  );
}
