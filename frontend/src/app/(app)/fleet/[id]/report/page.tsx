'use client';
import { useParams } from 'next/navigation';
import { RequireAuth } from '@/features/account/require-auth';
import { OrgShell } from '@/features/fleet/common';
import { Reports } from '@/features/fleet/report';

export default function Page() {
  const id = useParams<{ id: string }>()?.id ?? '';
  return <RequireAuth next={`/fleet/${id}/report`}><OrgShell id={id} tab="report">{(org) => <Reports org={org} />}</OrgShell></RequireAuth>;
}
