'use client';

import { RequireAuth } from '@/features/account/require-auth';
import { MyRequests } from '@/features/requests/customer-pages';

export default function Page() {
  return (
    <RequireAuth next="/me/requests">
      <MyRequests />
    </RequireAuth>
  );
}
