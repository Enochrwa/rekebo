'use client';

import { RequireAuth } from '@/features/account/require-auth';
import { MyArrivals } from '@/features/arrivals/mine';

export default function Page() {
  return (
    <RequireAuth next="/me/arrivals">
      <main className="rk-page">
        <MyArrivals />
      </main>
    </RequireAuth>
  );
}
