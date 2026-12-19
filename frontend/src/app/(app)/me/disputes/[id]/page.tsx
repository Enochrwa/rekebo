'use client';

import { useParams } from 'next/navigation';
import { RequireAuth } from '@/features/account/require-auth';
import { MyDisputeDetail } from '@/features/disputes/my-dispute';

export default function Page() {
  const id = useParams<{ id: string }>()?.id ?? '';
  return (
    <RequireAuth next={`/me/disputes/${id}`}>
      <MyDisputeDetail disputeId={id} />
    </RequireAuth>
  );
}
