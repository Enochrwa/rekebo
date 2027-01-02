'use client';

import { RequireAuth } from '@/features/account/require-auth';
import { ShopWizard } from '@/features/shop/wizard';

export default function NewShopPage() {
  return (
    <RequireAuth next="/shop/new">
      <main className="rk-page">
        <ShopWizard />
      </main>
    </RequireAuth>
  );
}
