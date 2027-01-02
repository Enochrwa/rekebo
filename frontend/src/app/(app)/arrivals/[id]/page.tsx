'use client';

import { useParams } from 'next/navigation';
import { ArrivalDetail } from '@/features/arrivals/detail';

export default function Page() {
  const id = useParams<{ id: string }>()?.id ?? '';
  return (
    <main className="rk-page">
      <ArrivalDetail id={id} />
    </main>
  );
}
