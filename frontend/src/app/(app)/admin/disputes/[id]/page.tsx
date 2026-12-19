'use client';

import { useParams } from 'next/navigation';
import { AdminShell } from '@/features/admin/admin-shell';
import { AdminDisputeDetail } from '@/features/admin/disputes';

export default function Page() {
  return (
    <AdminShell>
      <AdminDisputeDetail disputeId={useParams<{ id: string }>()?.id ?? ''} />
    </AdminShell>
  );
}
