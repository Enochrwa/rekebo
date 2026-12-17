'use client';

import { useParams } from 'next/navigation';
import { ShopThread } from '@/features/conversations/thread-pages';

export default function ShopThreadPage() {
  const p = useParams<{ id: string; conversationId: string }>();
  return <ShopThread businessId={p?.id ?? ''} conversationId={p?.conversationId ?? ''} />;
}
