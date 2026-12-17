'use client';

import { useParams } from 'next/navigation';
import { ShopMessages } from '@/features/conversations/inbox';

export default function ShopMessagesPage() {
  return <ShopMessages businessId={useParams<{ id: string }>()?.id ?? ''} />;
}
