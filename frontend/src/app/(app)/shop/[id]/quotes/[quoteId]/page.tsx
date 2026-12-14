'use client';

import { useParams } from 'next/navigation';
import { ShopQuoteDetail } from '@/features/quotes/shop-quotes';

export default function Page() {
  const p = useParams<{ id: string; requestId: string; quoteId: string }>();
  return <ShopQuoteDetail businessId={p?.id ?? ''} quoteId={p?.quoteId ?? ''} />;
}
