'use client';

import { useParams } from 'next/navigation';
import { PartsRadar } from '@/features/parts/radar';

export default function Page() {
  return <PartsRadar businessId={useParams<{ id: string }>()?.id ?? ''} />;
}
