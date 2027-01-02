'use client';

import { useParams } from 'next/navigation';
import { StoryDetail } from '@/features/community/stories';

export default function Page() {
  const id = useParams<{ id: string }>()?.id ?? '';
  return (
    <main className="mx-auto max-w-md p-6 pb-16">
      <StoryDetail id={id} />
    </main>
  );
}
