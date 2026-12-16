'use client';

import { useParams } from 'next/navigation';
import { ShopRepairDetail } from '@/features/tickets/shop-tickets';

export default function Page() {
  const p = useParams<{ id: string; ticketId: string }>();
  return <ShopRepairDetail businessId={p?.id ?? ''} ticketId={p?.ticketId ?? ''} />;
}
