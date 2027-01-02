'use client';

import { Page as Frame } from '@/components/ui/page';
import { useParams } from 'next/navigation';
import { StoryDetail } from '@/features/community/stories';

export default function Page() {
  const id = useParams<{ id: string }>()?.id ?? '';
  return (
    <Frame>
      <StoryDetail id={id} />
    </Frame>
  );
}
