'use client';
import { useParams } from 'next/navigation';
import { RequireAuth } from '@/features/account/require-auth';
import { OrgShell } from '@/features/fleet/common';
import { Devices } from '@/features/fleet/devices';

export default function Page() {
  const id = useParams<{ id: string }>()?.id ?? '';
  return <RequireAuth next={`/fleet/${id}`}><OrgShell id={id} tab="devices">{(org) => <Devices org={org} />}</OrgShell></RequireAuth>;
}
