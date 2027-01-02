import { BricolageGrotesque_700Bold } from '@expo-google-fonts/bricolage-grotesque/700Bold';
import { useFonts } from 'expo-font';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { useEffect, useState } from 'react';
import { AuthProvider, useAuthState } from '@/auth/auth-provider';
import { ClientConfigGate } from '@/lib/client-config';
import { ConnectivityBanner } from '@/lib/connectivity';
import { I18nProvider, useI18n } from '@/lib/i18n';
import { OutboxProvider } from '@/lib/outbox-provider';
import { PushProvider } from '@/lib/push/PushProvider';
import type { Locale } from '@rekebo/i18n';

function Gate() {
  const { status, user } = useAuthState();
  const { setLocale } = useI18n();
  // The profile language wins over the device language once we know it.
  useEffect(() => {
    if (user?.lang) setLocale(user.lang as Locale);
  }, [user?.lang, setLocale]);
  if (status === 'loading') return null; // splash stays up while the session is restored
  return (
    <Stack screenOptions={{ headerShown: false }}>
      <Stack.Protected guard={status === 'authenticated'}>
        <Stack.Screen name="(app)" />
      </Stack.Protected>
      <Stack.Protected guard={status === 'anonymous'}>
        <Stack.Screen name="(auth)" />
      </Stack.Protected>
    </Stack>
  );
}

export default function RootLayout() {
  // Headings fall back to the system font until this loads; nothing waits for it.
  useFonts({ BricolageGrotesque_700Bold });
  const [queryClient] = useState(() => new QueryClient({ defaultOptions: { queries: { retry: 1 } } }));
  return (
    <I18nProvider>
      <QueryClientProvider client={queryClient}>
        <ClientConfigGate>
          <AuthProvider>
            <OutboxProvider>
              <StatusBar style="auto" />
              <ConnectivityBanner />
              <PushProvider>
                <Gate />
              </PushProvider>
            </OutboxProvider>
          </AuthProvider>
        </ClientConfigGate>
      </QueryClientProvider>
    </I18nProvider>
  );
}
