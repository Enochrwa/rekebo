'use client';

import { useRouter, useSearchParams } from 'next/navigation';
import { Suspense } from 'react';
import { FindPage } from '@/features/find/find-page';
import { parseSearch } from '@/features/find/search-state';

function FindRoute() {
  const params = useSearchParams();
  const router = useRouter();
  // `near=1` in a shared link cannot restore a position (never in the URL); it simply starts off.
  const initial = { ...parseSearch(params ?? new URLSearchParams()), near: false };
  return <FindPage initial={initial} onChange={(q) => router.replace(q ? `/find?${q}` : '/find', { scroll: false })} />;
}

/** Public page — no sign-in. `useSearchParams` needs a Suspense boundary for static rendering. */
export default function Find() {
  return (
    <Suspense fallback={<div role="status" aria-busy="true" className="p-6 text-gray-600">…</div>}>
      <FindRoute />
    </Suspense>
  );
}
