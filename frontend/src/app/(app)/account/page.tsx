'use client';

import { useTranslations } from 'next-intl';
import { ConsentsPanel } from '@/features/account/consents-panel';
import { ClaimsBanner } from '@/features/claims/claims';
import { ProfileForm } from '@/features/account/profile-form';
import { RequireAuth } from '@/features/account/require-auth';
import { SessionsList } from '@/features/account/sessions-list';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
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
        <SessionsList />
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
