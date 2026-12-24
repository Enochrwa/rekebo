'use client';

import { useParams } from 'next/navigation';
import { Receipt } from '@/features/billing/receipt';

export default function Page() {
  const p = useParams<{ id: string; invoiceId: string }>();
  return <Receipt businessId={p?.id ?? ''} invoiceId={p?.invoiceId ?? ''} />;
}
