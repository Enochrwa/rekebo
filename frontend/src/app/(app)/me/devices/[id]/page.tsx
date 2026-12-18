'use client';

import { useParams } from 'next/navigation';
import { RequireAuth } from '@/features/account/require-auth';
import { DevicePage } from '@/features/devices/devices';

export default function Page() {
  const id = useParams<{ id: string }>()?.id ?? '';
  return (
    <RequireAuth next={`/me/devices/${id}`}>
      <DevicePage id={id} />
    </RequireAuth>
  );
}
