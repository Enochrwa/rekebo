'use client';

import { useTranslations } from 'next-intl';
import { AdminStats } from '@/features/admin/stats';

export default function AdminHome() {
  const t = useTranslations();
  return <main className="space-y-4 p-4 pb-16"><h1 className="text-2xl font-bold">{t('admin.title')}</h1><AdminStats /></main>;
}
