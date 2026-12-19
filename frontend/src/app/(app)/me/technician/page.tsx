'use client';

import { RequireAuth } from '@/features/account/require-auth';
import { MyTechnicianPassport } from '@/features/technician/my-passport';

export default function Page() {
  return (
    <RequireAuth next="/me/technician">
      <MyTechnicianPassport />
    </RequireAuth>
  );
}
