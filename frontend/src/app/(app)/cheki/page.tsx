'use client';
import { RequireAuth } from '@/features/account/require-auth';
import { MyInspections } from '@/features/cheki/customer';

export default function Page() {
  return <RequireAuth next="/cheki"><MyInspections /></RequireAuth>;
}
