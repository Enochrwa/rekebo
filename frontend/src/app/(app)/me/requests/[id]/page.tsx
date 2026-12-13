'use client';

import { useParams } from 'next/navigation';
import { RequireAuth } from '@/features/account/require-auth';
import { MyRequestPage } from '@/features/requests/customer-pages';

export default function Page() {
  const id = useParams<{ id: string }>()?.id ?? '';
  return (
    <RequireAuth next={`/me/requests/${id}`}>
      <MyRequestPage id={id} />
    </RequireAuth>
  );
}
