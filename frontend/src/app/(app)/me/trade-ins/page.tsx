'use client';

import { RequireAuth } from '@/features/account/require-auth';
import { MyTradeIns } from '@/features/tradein/owner';

export default function Page() {
  return <RequireAuth next="/me/trade-ins"><MyTradeIns /></RequireAuth>;
}
