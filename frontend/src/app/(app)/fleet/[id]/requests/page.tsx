'use client';
import { useParams } from 'next/navigation';
import { RequireAuth } from '@/features/account/require-auth';
import { OrgShell } from '@/features/fleet/common';
import { Requests } from '@/features/fleet/requests';

export default function Page() {
  const id = useParams<{ id: string }>()?.id ?? '';
  return <RequireAuth next={`/fleet/${id}/requests`}><OrgShell id={id} tab="requests">{(org) => <Requests org={org} />}</OrgShell></RequireAuth>;
}
