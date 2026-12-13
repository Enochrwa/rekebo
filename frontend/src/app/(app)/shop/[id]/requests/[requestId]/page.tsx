'use client';

import { useParams } from 'next/navigation';
import { ShopRequest } from '@/features/requests/shop-pages';

export default function Page() {
  const p = useParams<{ id: string; requestId: string }>();
  return <ShopRequest businessId={p?.id ?? ''} requestId={p?.requestId ?? ''} />;
}
