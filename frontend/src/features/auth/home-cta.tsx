'use client';

import { useTranslations } from 'next-intl';
import { ButtonLink } from '@/components/ui/button';
import { useAuthState } from './auth-provider';
import { GetApp } from './get-app';

export function HomeCta() {
  const t = useTranslations();
  const { status } = useAuthState();
  if (status === 'loading') return <div aria-hidden className="min-h-12" />;
  // Signed-in people get their shortcuts from HomeNow; here is only what remains.
  return (
    <div className="flex flex-col gap-3">
      {status === 'authenticated' ? <GetApp /> : <ButtonLink href="/login" variant="secondary">{t('nav.signIn')}</ButtonLink>}
    </div>
  );
}
