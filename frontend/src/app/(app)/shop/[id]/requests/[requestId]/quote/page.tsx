'use client';

import { useParams } from 'next/navigation';
import { QuoteBuilder } from '@/features/quotes/builder';

export default function Page() {
  const p = useParams<{ id: string; requestId: string; quoteId: string }>();
  return <QuoteBuilder businessId={p?.id ?? ''} requestId={p?.requestId ?? ''} />;
}
