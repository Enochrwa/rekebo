'use client';

import { RequireAuth } from '@/features/account/require-auth';
import { MyRepairs } from '@/features/tickets/customer-ticket';

export default function Page() {
  return (
    <RequireAuth next="/me/repairs">
      <MyRepairs />
    </RequireAuth>
  );
}
