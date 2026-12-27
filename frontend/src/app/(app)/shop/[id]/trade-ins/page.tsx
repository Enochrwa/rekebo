'use client';

import { useParams } from 'next/navigation';
import { ShopTradeIns } from '@/features/tradein/shop';

export default function Page() {
  return <ShopTradeIns businessId={useParams<{ id: string }>()?.id ?? ''} />;
}
