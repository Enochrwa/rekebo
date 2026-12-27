'use client';

import { useParams } from 'next/navigation';
import { RequireAuth } from '@/features/account/require-auth';
import { TradeInDetail } from '@/features/tradein/owner';

export default function Page() {
  const id = useParams<{ id: string }>()?.id ?? '';
  return <RequireAuth next={`/me/trade-ins/${id}`}><TradeInDetail id={id} /></RequireAuth>;
}
