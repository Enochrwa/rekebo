'use client';
import { useParams } from 'next/navigation';
import { RequireAuth } from '@/features/account/require-auth';
import { OrgShell } from '@/features/fleet/common';
import { ImportSheet } from '@/features/fleet/import';

export default function Page() {
  const id = useParams<{ id: string }>()?.id ?? '';
  return <RequireAuth next={`/fleet/${id}/import`}><OrgShell id={id} tab="import">{(org) => <ImportSheet org={org} />}</OrgShell></RequireAuth>;
}
