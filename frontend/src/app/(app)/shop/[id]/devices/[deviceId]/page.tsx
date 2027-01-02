'use client';

import { useParams } from 'next/navigation';
import { ShopDeviceView } from '@/features/devices/shop-device';

export default function Page() {
  const p = useParams<{ id: string; deviceId: string }>();
  return <main className="rk-page"><ShopDeviceView businessId={p?.id ?? ''} deviceId={p?.deviceId ?? ''} /></main>;
}
