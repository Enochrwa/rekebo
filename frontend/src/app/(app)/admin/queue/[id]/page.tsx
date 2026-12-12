'use client';

import { useParams } from 'next/navigation';
import { RequestDetail } from '@/features/admin/request-detail';

export default function RequestPage() {
  return <main className="p-4 pb-16"><RequestDetail id={useParams<{ id: string }>()?.id ?? ''} /></main>;
}
