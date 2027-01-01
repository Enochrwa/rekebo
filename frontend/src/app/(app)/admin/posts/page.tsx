'use client';

import { ArrivalModeration } from '@/features/arrivals/moderation';
import { PostModeration } from '@/features/social/moderation';

export default function Page() {
  return (
    <div className="space-y-8">
      <PostModeration />
      <ArrivalModeration />
    </div>
  );
}
