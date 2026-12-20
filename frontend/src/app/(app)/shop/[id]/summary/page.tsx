'use client';

import { useParams } from 'next/navigation';
import { ShopSummary } from '@/features/summary/shop-summary';

export default function Page() {
  return <ShopSummary businessId={useParams<{ id: string }>()?.id ?? ''} />;
}
