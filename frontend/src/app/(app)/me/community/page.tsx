'use client';

import { RequireAuth } from '@/features/account/require-auth';
import { MyCommunity } from '@/features/community/mine';

export default function Page() {
  return (
    <RequireAuth next="/me/community">
      <main className="mx-auto max-w-md p-6 pb-16">
        <MyCommunity />
      </main>
    </RequireAuth>
  );
}
