'use client';

import { useParams } from 'next/navigation';
import { ShopRepairs } from '@/features/tickets/shop-tickets';

export default function Page() {
  return <ShopRepairs businessId={useParams<{ id: string }>()?.id ?? ''} />;
}
