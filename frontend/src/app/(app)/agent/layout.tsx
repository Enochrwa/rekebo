'use client';

import { useTranslations } from 'next-intl';
import type { ReactNode } from 'react';
import { Alert } from '@/components/ui/alert';
import { RequireAuth } from '@/features/account/require-auth';
import { useAuthState } from '@/features/auth/auth-provider';
import { MfaGate } from '@/features/auth/mfa';
import { isAgent } from '@/lib/permissions';

function Gate({ children }: { children: ReactNode }) {
  const t = useTranslations();
  const { user } = useAuthState();
  if (!isAgent(user?.roles)) return <main className="mx-auto max-w-md p-6"><Alert kind="error">{t('agent.forbidden')}</Alert></main>;
  return <div className="mx-auto max-w-md p-4 pb-16"><MfaGate>{children}</MfaGate></div>;
}

export default function AgentLayout({ children }: { children: ReactNode }) {
  return <RequireAuth next="/agent"><Gate>{children}</Gate></RequireAuth>;
}
