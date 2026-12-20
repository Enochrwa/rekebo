'use client';

import { useParams } from 'next/navigation';
import { ShopDisputes } from '@/features/disputes/shop-disputes';

export default function Page() {
  return <ShopDisputes businessId={useParams<{ id: string }>()?.id ?? ''} />;
}
