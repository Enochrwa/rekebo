'use client';

import { GetApp } from '@/features/auth/get-app';
import { RequireAuth } from '@/features/account/require-auth';
import { MyShops } from '@/features/shop/my-shops';

export default function ShopsPage() {
  return (
    <RequireAuth next="/shop">
      <main className="mx-auto max-w-md p-6 pb-16">
        <div className="mb-4"><GetApp variant="shop" /></div>
        <MyShops />
      </main>
    </RequireAuth>
  );
}
