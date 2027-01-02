'use client';

import { useRouter, useSearchParams } from 'next/navigation';
import { Suspense } from 'react';
import { LoginFlow } from '@/features/auth/login-flow';
import { useAuthState } from '@/features/auth/auth-provider';
import { safeNext } from '@/lib/env';
import { useEffect } from 'react';

function LoginInner() {
  const router = useRouter();
  const next = safeNext(useSearchParams()?.get('next'));
  const { status } = useAuthState();
  useEffect(() => {
    if (status === 'authenticated') router.replace(next);
  }, [status, next, router]);
  return <LoginFlow onSignedIn={() => router.replace(next)} />;
}

export default function LoginPage() {
  return (
    <main className="rk-page flex min-h-dvh flex-col justify-center">
      <Suspense>
        <LoginInner />
      </Suspense>
    </main>
  );
}
