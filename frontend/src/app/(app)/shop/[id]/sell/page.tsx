'use client';

import { useParams, useSearchParams } from 'next/navigation';
import { Suspense } from 'react';
import { SellDesk } from '@/features/market/sell';

function Sell() {
  const device = useSearchParams()?.get('device') ?? undefined;
  return <SellDesk businessId={useParams<{ id: string }>()?.id ?? ''} {...(device ? { device } : {})} />;
}

export default function Page() {
  return <Suspense><Sell /></Suspense>;
}
