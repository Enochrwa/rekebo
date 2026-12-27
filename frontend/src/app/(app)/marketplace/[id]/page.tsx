'use client';

import { useParams } from 'next/navigation';
import { ListingDetail } from '@/features/market/detail';

export default function Page() {
  return <ListingDetail id={useParams<{ id: string }>()?.id ?? ''} />;
}
