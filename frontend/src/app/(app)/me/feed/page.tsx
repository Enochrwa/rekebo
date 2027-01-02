'use client';

import { RequireAuth } from '@/features/account/require-auth';
import { Feed } from '@/features/social/feed';

export default function Page() {
  return (
    <RequireAuth next="/me/feed">
      <main className="rk-page">
        <Feed />
      </main>
    </RequireAuth>
  );
}
