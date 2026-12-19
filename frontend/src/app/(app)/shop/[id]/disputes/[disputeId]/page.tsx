'use client';

import { useParams } from 'next/navigation';
import { ShopDisputeDetail } from '@/features/disputes/shop-disputes';

export default function Page() {
  const p = useParams<{ id: string; disputeId: string }>();
  return <ShopDisputeDetail businessId={p?.id ?? ''} disputeId={p?.disputeId ?? ''} />;
}
