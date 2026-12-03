import { ApiError, type AuthManager, type AuthState } from '@rekebo/api-client';
import { messages } from '@rekebo/i18n';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render } from '@testing-library/react';
import { NextIntlClientProvider } from 'next-intl';
import type { ReactElement } from 'react';
import { vi } from 'vitest';
import { AuthProvider } from '@/features/auth/auth-provider';

export const ok = (data: unknown, status = 200) => ({ data, response: new Response(null, { status }) });

export function fakeManager(overrides: Record<string, unknown> = {}, state?: Partial<AuthState>) {
  const current: AuthState = { status: 'anonymous', user: null, offline: false, ...state };
  const manager = {
    getState: () => current,
    subscribe: () => () => undefined,
    restore: vi.fn(async () => current),
    requestOtp: vi.fn(async () => ({ status: 'accepted', expires_in: 300, resend_after: 30 })),
    verifyOtp: vi.fn(async () => ({})),
    logout: vi.fn(async () => undefined),
    setUser: vi.fn(),
    client: { GET: vi.fn(), PATCH: vi.fn(), PUT: vi.fn(), DELETE: vi.fn(), POST: vi.fn() },
    ...overrides,
  };
  return manager as unknown as AuthManager & {
    requestOtp: ReturnType<typeof vi.fn>;
    verifyOtp: ReturnType<typeof vi.fn>;
    client: Record<'GET' | 'PATCH' | 'PUT' | 'DELETE' | 'POST', ReturnType<typeof vi.fn>>;
  };
}

export function renderWith(ui: ReactElement, manager: AuthManager) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <NextIntlClientProvider locale="en" messages={messages.en}>
      <QueryClientProvider client={qc}>
        <AuthProvider manager={manager}>{ui}</AuthProvider>
      </QueryClientProvider>
    </NextIntlClientProvider>,
  );
}

export const apiError = (code: string, status: number, body: Record<string, unknown> = {}, retryAfter?: number) =>
  new ApiError(status, code, { code, ...body }, retryAfter);
