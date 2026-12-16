'use client';

import { useParams } from 'next/navigation';
import { ShopReviews } from '@/features/reviews/shop-reviews';

export default function Page() {
  return <ShopReviews businessId={useParams<{ id: string }>()?.id ?? ''} />;
}
