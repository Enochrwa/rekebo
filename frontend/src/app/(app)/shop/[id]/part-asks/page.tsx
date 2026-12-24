'use client';

import { useParams } from 'next/navigation';
import { PartAsks } from '@/features/parts/asks';

export default function Page() {
  return <PartAsks businessId={useParams<{ id: string }>()?.id ?? ''} />;
}
