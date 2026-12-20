'use client';

import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useAuthState } from './auth-provider';
import { GetApp } from './get-app';

export function HomeCta() {
  const t = useTranslations();
  const { status } = useAuthState();
  if (status === 'loading') return <div aria-hidden className="min-h-12" />;
  const authed = status === 'authenticated';
  return (
    <div className="flex flex-col gap-3">
      <Link
        href={authed ? '/shop' : '/login'}
        className="inline-flex min-h-12 items-center justify-center rounded-lg bg-teal-600 px-4 font-semibold text-white hover:bg-teal-700"
      >
        {authed ? t('shop.listTitle') : t('nav.signIn')}
      </Link>
      {authed ? <GetApp /> : null}
      {authed ? (
        <Link href="/account" className="inline-flex min-h-12 items-center justify-center rounded-lg border border-gray-300 px-4 font-semibold">
          {t('nav.account')}
        </Link>
      ) : null}
    </div>
  );
}
