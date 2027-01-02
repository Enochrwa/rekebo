'use client';

import { Page as Frame } from '@/components/ui/page';
import { RequireAuth } from '@/features/account/require-auth';
import { MyCommunity } from '@/features/community/mine';

export default function Page() {
  return (
    <RequireAuth next="/me/community">
      <Frame>
        <MyCommunity />
      </Frame>
    </RequireAuth>
  );
}
