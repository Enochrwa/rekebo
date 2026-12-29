'use client';
import { RequireAuth } from '@/features/account/require-auth';
import { FleetHome } from '@/features/fleet/home';

export default function Page() {
  return <RequireAuth next="/fleet"><FleetHome /></RequireAuth>;
}
