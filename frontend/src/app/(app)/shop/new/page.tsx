'use client';

import { RequireAuth } from '@/features/account/require-auth';
import { ShopWizard } from '@/features/shop/wizard';

export default function NewShopPage() {
  return (
    <RequireAuth next="/shop/new">
      <main className="mx-auto max-w-md p-6 pb-16">
        <ShopWizard />
      </main>
    </RequireAuth>
  );
}
