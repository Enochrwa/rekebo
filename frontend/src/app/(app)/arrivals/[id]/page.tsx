'use client';

import { useParams } from 'next/navigation';
import { ArrivalDetail } from '@/features/arrivals/detail';

export default function Page() {
  const id = useParams<{ id: string }>()?.id ?? '';
  return (
    <main className="mx-auto max-w-md p-6 pb-16">
      <ArrivalDetail id={id} />
    </main>
  );
}
