import { NextIntlClientProvider } from 'next-intl';
import type { ReactNode } from 'react';
import { RegisterServiceWorker } from '@/features/common/register-sw';
import { LegalFooter } from '@/features/legal/legal-footer';
import { AppNav } from '@/features/nav/app-nav';
import { Providers } from './providers';

/**
 * Interactive app routes (home, login, account, shop management) get the client runtime: i18n
 * messages, React Query and the auth session. The public shop page (`/[slug]`) lives OUTSIDE this
 * group on purpose — it is a server-rendered page that must load fast on a 3G phone.
 */
export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <NextIntlClientProvider>
      <Providers>
        <RegisterServiceWorker />
        <AppNav />
        {children}
        <LegalFooter />
      </Providers>
    </NextIntlClientProvider>
  );
}
