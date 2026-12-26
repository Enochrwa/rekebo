'use client';

import { useParams } from 'next/navigation';
import { Payouts } from '@/features/commission/shop';

export default function Page() {
  return <Payouts businessId={useParams<{ id: string }>()?.id ?? ''} />;
}
