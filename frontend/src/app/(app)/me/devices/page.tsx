'use client';

import { RequireAuth } from '@/features/account/require-auth';
import { MyDevices } from '@/features/devices/devices';

export default function Page() {
  return (
    <RequireAuth next="/me/devices">
      <MyDevices />
    </RequireAuth>
  );
}
