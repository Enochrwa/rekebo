'use client';
import { useParams } from 'next/navigation';
import { PublicReport } from '@/features/cheki/detail';

export default function Page() {
  return <PublicReport code={useParams<{ code: string }>()?.code ?? ''} />;
}
