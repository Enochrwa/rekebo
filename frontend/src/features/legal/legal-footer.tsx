'use client';

import { useTranslations } from 'next-intl';
import Link from 'next/link';

/** The privacy notice and terms must be reachable from every screen of the app. */
export function LegalFooter() {
  const t = useTranslations();
  return (
    <footer className="mx-auto max-w-4xl px-4 py-6">
      <nav aria-label={t('legal.footer')} className="flex flex-wrap gap-4 text-sm text-gray-600">
        <Link href="/legal/privacy" className="underline">{t('legal.privacy.title')}</Link>
        <Link href="/legal/terms" className="underline">{t('legal.terms.title')}</Link>
        <a href="/devices" className="underline">{t('care.catalogue.title')}</a>
        <a href="/pricing" className="underline">{t('billing.pricingLink')}</a>
      </nav>
    </footer>
  );
}
