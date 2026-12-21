'use client';

import { useTranslations } from 'next-intl';
import { ConsentsPanel } from '@/features/account/consents-panel';
import { ClaimsBanner } from '@/features/claims/claims';
import { ProfileForm } from '@/features/account/profile-form';
import { RequireAuth } from '@/features/account/require-auth';
import { SessionsList } from '@/features/account/sessions-list';
import { SecurityPanel } from '@/features/auth/mfa';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import Link from 'next/link';
import { useRouter } from 'next/navigation';

export default function AccountPage() {
  const t = useTranslations();
  const auth = useAuthManager();
  const router = useRouter();
  return (
    <RequireAuth next="/account">
      <main className="mx-auto max-w-md space-y-8 p-6 pb-16">
        <h1 className="text-2xl font-bold">{t('account.title')}</h1>
        <ClaimsBanner />
        <ProfileForm />
        <ConsentsPanel />
        <SecurityPanel />
        <SessionsList />
        <nav aria-label={t('account.more')} className="space-y-2">
          <Link href="/me/technician" className="flex min-h-12 items-center rounded-lg border border-gray-300 px-4 font-semibold">{t('technician.link')}</Link>
          <Link href="/account/privacy" className="flex min-h-12 items-center rounded-lg border border-gray-300 px-4 font-semibold">{t('privacy.link')}</Link>
        </nav>
        <Button
          variant="secondary"
          onClick={async () => {
            await auth.logout();
            router.replace('/');
          }}
        >
          {t('auth.signOut')}
        </Button>
      </main>
    </RequireAuth>
  );
}
