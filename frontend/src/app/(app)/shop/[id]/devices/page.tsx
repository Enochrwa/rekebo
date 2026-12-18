'use client';

import { useParams } from 'next/navigation';
import { ShopSharedDevices } from '@/features/devices/shop-device';

export default function Page() {
  return <ShopSharedDevices businessId={useParams<{ id: string }>()?.id ?? ''} />;
}
