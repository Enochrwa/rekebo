'use client';

import { RequireAuth } from '@/features/account/require-auth';
import { Feed } from '@/features/social/feed';

export default function Page() {
  return (
    <RequireAuth next="/me/feed">
      <main className="mx-auto max-w-md p-6 pb-16">
        <Feed />
      </main>
    </RequireAuth>
  );
}
