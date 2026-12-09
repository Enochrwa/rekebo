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
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center p-6">
      <Suspense>
        <LoginInner />
      </Suspense>
    </main>
  );
}
