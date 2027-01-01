'use client';

import { useParams } from 'next/navigation';
import { canManageCatalogue, useShop } from '@/features/dashboard/shop-shell';
import { ShopPosts } from '@/features/social/shop-posts';

export default function Page() {
  const id = useParams<{ id: string }>()?.id ?? '';
  const shop = useShop(id);
  return (
    <main className="p-6 pb-16">
      <ShopPosts businessId={id} manage={canManageCatalogue(shop.data?.my_role)} />
    </main>
  );
}
