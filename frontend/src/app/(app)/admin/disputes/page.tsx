'use client';

import { AdminShell } from '@/features/admin/admin-shell';
import { AdminDisputes } from '@/features/admin/disputes';

export default function Page() {
  return (
    <AdminShell>
      <AdminDisputes />
    </AdminShell>
  );
}
