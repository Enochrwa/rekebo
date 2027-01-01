'use client';

import { Suspense } from 'react';
import { useSearchParams } from 'next/navigation';
import { RequireAuth } from '@/features/account/require-auth';
import { Following } from '@/features/social/following';

/** Keeps `?shop=` through sign-in, so "Follow this shop" still works for a new visitor. */
function Gate() {
  const shop = useSearchParams()?.get('shop');
  return (
    <RequireAuth next={shop ? `/me/following?shop=${encodeURIComponent(shop)}` : '/me/following'}>
      <main className="mx-auto max-w-md p-6 pb-16">
        <Following />
      </main>
    </RequireAuth>
  );
}

export default function Page() {
  return (
    <Suspense>
      <Gate />
    </Suspense>
  );
}
