'use client';

import { LoadingState } from '@/components/ui/states';
import { useRouter } from 'next/navigation';
import { useEffect, type ReactNode } from 'react';
import { useAuthState } from '@/features/auth/auth-provider';

/** Client-side gate. The API is the real authority — this only avoids showing empty pages. */
export function RequireAuth({ children, next }: { children: ReactNode; next: string }) {
  const { status } = useAuthState();
  const router = useRouter();
  useEffect(() => {
    if (status === 'anonymous') router.replace(`/login?next=${encodeURIComponent(next)}`);
  }, [status, next, router]);
  if (status !== 'authenticated') {
    return <div className="rk-page"><LoadingState label="…" /></div>;
  }
  return <>{children}</>;
}
