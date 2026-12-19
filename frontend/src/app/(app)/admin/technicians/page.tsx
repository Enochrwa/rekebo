'use client';

import { AdminShell } from '@/features/admin/admin-shell';
import { AdminCredentials } from '@/features/admin/technicians';

export default function Page() {
  return (
    <AdminShell>
      <AdminCredentials />
    </AdminShell>
  );
}
