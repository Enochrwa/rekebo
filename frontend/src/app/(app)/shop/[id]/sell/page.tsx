'use client';

import { useParams } from 'next/navigation';
import { SellDesk } from '@/features/market/sell';

export default function Page() {
  return <SellDesk businessId={useParams<{ id: string }>()?.id ?? ''} />;
}
