'use client';

import { useTranslations } from 'next-intl';
import { AgentHome } from '@/features/agent/agent-home';

export default function AgentPage() {
  const t = useTranslations();
  return <main className="space-y-4"><h1 className="rk-title">{t('agent.title')}</h1><AgentHome /></main>;
}
