'use client';

import { RequireAuth } from '@/features/account/require-auth';
import { PrivacyPage } from '@/features/privacy/privacy';

export default function Page() {
  return (
    <RequireAuth next="/account/privacy">
      <PrivacyPage />
    </RequireAuth>
  );
}
