'use client';

import { RequireAuth } from '@/features/account/require-auth';
import { AcceptTransfer } from '@/features/devices/devices';

export default function Page() {
  return (
    <RequireAuth next="/me/devices/accept">
      <AcceptTransfer />
    </RequireAuth>
  );
}
