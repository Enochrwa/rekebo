'use client';

import { RequireAuth } from '@/features/account/require-auth';
import { NoticeList, PreferencesPanel } from '@/features/notifications/notices';
import { PhonesPanel } from '@/features/notifications/phones';

export default function Page() {
  return (
    <RequireAuth next="/me/notifications">
      <main className="mx-auto max-w-md space-y-8 p-6 pb-16">
        <NoticeList />
        <PreferencesPanel />
        <PhonesPanel />
      </main>
    </RequireAuth>
  );
}
