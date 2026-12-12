'use client';

import Link from 'next/link';
import { useTranslations } from 'next-intl';
import { OnboardForm } from '@/features/agent/onboard-form';

export default function OnboardPage() {
  const t = useTranslations();
  return <main className="space-y-4"><Link href="/agent" className="text-sm text-teal-700 underline">{t('agent.back')}</Link><h1 className="text-2xl font-bold">{t('agent.onboard.title')}</h1><p className="text-gray-700">{t('agent.onboard.intro')}</p><OnboardForm /></main>;
}
