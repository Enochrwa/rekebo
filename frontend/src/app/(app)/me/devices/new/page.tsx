'use client';

import { RequireAuth } from '@/features/account/require-auth';
import { RegisterDevice } from '@/features/devices/devices';

export default function Page() {
  return (
    <RequireAuth next="/me/devices/new">
      <RegisterDevice />
    </RequireAuth>
  );
}
