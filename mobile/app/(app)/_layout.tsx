import { Stack } from 'expo-router';
import { useI18n } from '@/lib/i18n';

export default function AppLayout() {
  const { t } = useI18n();
  return (
    <Stack>
      <Stack.Screen name="index" options={{ headerShown: false }} />
      <Stack.Screen name="account" options={{ title: t('account.title') }} />
    </Stack>
  );
}
