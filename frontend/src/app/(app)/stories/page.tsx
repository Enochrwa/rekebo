'use client';

import { StoryList } from '@/features/community/stories';

export default function Page() {
  return (
    <main className="mx-auto max-w-md p-6 pb-16">
      <StoryList />
    </main>
  );
}
