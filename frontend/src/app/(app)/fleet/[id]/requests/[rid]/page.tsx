'use client';
import { useParams } from 'next/navigation';
import { RequireAuth } from '@/features/account/require-auth';
import { OrgShell } from '@/features/fleet/common';
import { RequestDetail } from '@/features/fleet/requests';

export default function Page() {
  const params = useParams<{ id: string; rid: string }>();
  const id = params?.id ?? '';
  const rid = params?.rid ?? '';
  return <RequireAuth next={`/fleet/${id}/requests/${rid}`}><OrgShell id={id} tab="requests">{(org) => <RequestDetail org={org} requestId={rid} />}</OrgShell></RequireAuth>;
}
