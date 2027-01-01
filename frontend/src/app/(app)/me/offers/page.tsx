'use client';

import { RequireAuth } from '@/features/account/require-auth';
import { OffersConsent } from '@/features/social/offers';

export default function Page() {
  return (
    <RequireAuth next="/me/offers">
      <main className="mx-auto max-w-md p-6 pb-16">
        <OffersConsent />
      </main>
    </RequireAuth>
  );
}
