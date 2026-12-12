'use client';

import { useSearchParams } from 'next/navigation';
import { Suspense } from 'react';
import { useTranslations } from 'next-intl';
import { VerificationQueue } from '@/features/admin/queue';

function Inner() {
  const t = useTranslations();
  const qa = useSearchParams()?.get('qa') === '1';
  return <main className="space-y-4 p-4 pb-16"><h1 className="text-2xl font-bold">{t('admin.nav.queue')}</h1><VerificationQueue initialQa={qa} /></main>;
}

export default function QueuePage() {
  return <Suspense fallback={null}><Inner /></Suspense>;
}
