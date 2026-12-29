'use client';
import { useSearchParams } from 'next/navigation';
import { Suspense } from 'react';
import { RequireAuth } from '@/features/account/require-auth';
import { BookInspection } from '@/features/cheki/customer';

function Form() {
  const q = useSearchParams();
  const listing = q?.get('listing') ?? null;
  const device = q?.get('device') ?? null;
  const next = `/cheki/new?${listing ? `listing=${encodeURIComponent(listing)}` : `device=${encodeURIComponent(device ?? '')}`}`;
  return <RequireAuth next={next}><BookInspection listingId={listing} deviceId={device} /></RequireAuth>;
}

export default function Page() {
  return <Suspense><Form /></Suspense>;
}
