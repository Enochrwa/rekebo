'use client';

import { useParams } from 'next/navigation';
import { WalkIn } from '@/features/quotes/walk-in';

export default function Page() {
  const p = useParams<{ id: string; requestId: string; quoteId: string }>();
  return <WalkIn businessId={p?.id ?? ''} />;
}
