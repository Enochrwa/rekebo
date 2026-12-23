'use client';

import { useParams } from 'next/navigation';
import { SupplierDesk } from '@/features/parts/supplier';

export default function Page() {
  return <SupplierDesk businessId={useParams<{ id: string }>()?.id ?? ''} />;
}
