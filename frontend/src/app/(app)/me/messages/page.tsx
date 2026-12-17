'use client';

import { RequireAuth } from '@/features/account/require-auth';
import { MyMessages } from '@/features/conversations/inbox';

export default function MyMessagesPage() {
  return (
    <RequireAuth next="/me/messages">
      <MyMessages />
    </RequireAuth>
  );
}
