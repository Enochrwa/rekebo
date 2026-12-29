'use client';
import { RequireAuth } from '@/features/account/require-auth';
import { InspectorDesk } from '@/features/cheki/inspector';

export default function Page() {
  return <RequireAuth next="/cheki/inspector"><InspectorDesk /></RequireAuth>;
}
