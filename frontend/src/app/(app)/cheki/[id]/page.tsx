'use client';
import { useParams } from 'next/navigation';
import { RequireAuth } from '@/features/account/require-auth';
import { InspectionDetail } from '@/features/cheki/detail';

export default function Page() {
  const id = useParams<{ id: string }>()?.id ?? '';
  return <RequireAuth next={`/cheki/${id}`}><InspectionDetail id={id} /></RequireAuth>;
}
