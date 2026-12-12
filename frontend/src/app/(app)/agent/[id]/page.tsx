'use client';

import { useParams } from 'next/navigation';
import { AgentVisit } from '@/features/agent/visit';

export default function AgentShopPage() {
  return <main><AgentVisit businessId={useParams<{ id: string }>()?.id ?? ''} /></main>;
}
