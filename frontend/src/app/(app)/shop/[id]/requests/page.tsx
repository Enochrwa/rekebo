'use client';

import { useParams } from 'next/navigation';
import { ShopInbox } from '@/features/requests/shop-pages';

export default function Page() {
  return <ShopInbox businessId={useParams<{ id: string }>()?.id ?? ''} />;
}
