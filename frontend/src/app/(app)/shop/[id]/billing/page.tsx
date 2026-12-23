'use client';

import { useParams } from 'next/navigation';
import { ShopBilling } from '@/features/billing/shop-billing';

export default function Page() {
  return <ShopBilling businessId={useParams<{ id: string }>()?.id ?? ''} />;
}
