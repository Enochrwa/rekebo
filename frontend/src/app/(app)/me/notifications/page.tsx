'use client';

import { RequireAuth } from '@/features/account/require-auth';
import { NoticeList, PreferencesPanel } from '@/features/notifications/notices';
import { PhonesPanel } from '@/features/notifications/phones';

export default function Page() {
  return (
    <RequireAuth next="/me/notifications">
      <main className="rk-page">
        <NoticeList />
        <PreferencesPanel />
        <PhonesPanel />
      </main>
    </RequireAuth>
  );
}
