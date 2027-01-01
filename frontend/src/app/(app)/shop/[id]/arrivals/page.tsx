'use client';

import { useParams } from 'next/navigation';
import { ShopArrivals } from '@/features/arrivals/shop';
import { canManageCatalogue, useShop } from '@/features/dashboard/shop-shell';

export default function Page() {
  const id = useParams<{ id: string }>()?.id ?? '';
  const shop = useShop(id);
  return (
    <main className="p-6 pb-16">
      <ShopArrivals businessId={id} manage={canManageCatalogue(shop.data?.my_role)} />
    </main>
  );
}
