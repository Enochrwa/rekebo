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
      <main className="rk-page">
        <h1 className="rk-title">{t('account.title')}</h1>
        <ClaimsBanner />
        <ProfileForm />
        <ConsentsPanel />
        <SecurityPanel />
        <SessionsList />
        <nav aria-label={t('account.more')} className="space-y-2">
          <Link href="/me/technician" className="rk-btn rk-btn-secondary">{t('technician.link')}</Link>
          <Link href="/account/privacy" className="rk-btn rk-btn-secondary">{t('privacy.link')}</Link>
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
