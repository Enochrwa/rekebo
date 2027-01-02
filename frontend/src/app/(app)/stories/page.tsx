'use client';

import { Page as Frame } from '@/components/ui/page';
import { StoryList } from '@/features/community/stories';

export default function Page() {
  return (
    <Frame>
      <StoryList />
    </Frame>
  );
}
