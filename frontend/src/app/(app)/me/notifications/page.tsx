'use client';

import { RequireAuth } from '@/features/account/require-auth';
import { NoticeList, PreferencesPanel } from '@/features/notifications/notices';

export default function Page() {
  return (
    <RequireAuth next="/me/notifications">
      <main className="mx-auto max-w-md space-y-8 p-6 pb-16">
        <NoticeList />
        <PreferencesPanel />
      </main>
    </RequireAuth>
  );
}
