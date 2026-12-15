'use client';

import { useParams } from 'next/navigation';
import { ShopQuotes } from '@/features/quotes/shop-quotes';

export default function Page() {
  const p = useParams<{ id: string; requestId: string; quoteId: string }>();
  return <ShopQuotes businessId={p?.id ?? ''} />;
}
