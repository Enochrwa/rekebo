'use client';
import { useParams } from 'next/navigation';
import { RequireAuth } from '@/features/account/require-auth';
import { OrgShell } from '@/features/fleet/common';
import { People } from '@/features/fleet/people';

export default function Page() {
  const id = useParams<{ id: string }>()?.id ?? '';
  return <RequireAuth next={`/fleet/${id}/people`}><OrgShell id={id} tab="people">{(org) => <People org={org} />}</OrgShell></RequireAuth>;
}
