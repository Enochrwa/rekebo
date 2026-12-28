'use client';
import { useParams } from 'next/navigation';
import { ShopFleetDetail } from '@/features/fleet/shop';

export default function Page() {
  const params = useParams<{ id: string; rid: string }>();
  return <ShopFleetDetail businessId={params?.id ?? ''} requestId={params?.rid ?? ''} />;
}
