'use client';

import { useParams } from 'next/navigation';
import { RequireAuth } from '@/features/account/require-auth';
import { MyThread } from '@/features/conversations/thread-pages';

export default function MyThreadPage() {
  const id = useParams<{ id: string }>()?.id ?? '';
  return (
    <RequireAuth next={`/me/messages/${id}`}>
      <MyThread conversationId={id} />
    </RequireAuth>
  );
}
