'use client';

import { useParams } from 'next/navigation';
import { PartOrders } from '@/features/parts/orders';

export default function Page() {
  return <PartOrders businessId={useParams<{ id: string }>()?.id ?? ''} />;
}
