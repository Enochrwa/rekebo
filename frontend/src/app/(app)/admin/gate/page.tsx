'use client';

import { AdminShell } from '@/features/admin/admin-shell';
import { AdminGate } from '@/features/admin/gate';

export default function Page() {
  return (
    <AdminShell>
      <AdminGate />
    </AdminShell>
  );
}
