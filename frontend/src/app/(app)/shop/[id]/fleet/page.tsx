'use client';
import { useParams } from 'next/navigation';
import { ShopFleetList } from '@/features/fleet/shop';

export default function Page() {
  return <ShopFleetList businessId={useParams<{ id: string }>()?.id ?? ''} />;
}
