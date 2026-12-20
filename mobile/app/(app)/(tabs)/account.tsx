import { useRouter } from 'expo-router';
import { ScrollView } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { ClaimsCard } from '@/features/claims/ClaimsCard';
import { ConsentsSection } from '@/account/ConsentsSection';
import { ProfileSection } from '@/account/ProfileSection';
import { SessionsSection } from '@/account/SessionsSection';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Button, useTheme } from '@/ui';

export default function Account() {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 24, gap: 28, paddingBottom: 64 }} keyboardShouldPersistTaps="handled">
      <ClaimsCard />
      <ProfileSection />
      <ConsentsSection />
      <SessionsSection />
      <Button variant="secondary" title={t('technician.link')} onPress={() => push(router, '/technician')} testID="open-technician" />
      <Button variant="secondary" title={t('privacy.link')} onPress={() => push(router, '/privacy')} testID="open-privacy" />
      <Button
        variant="secondary"
        title={t('auth.signOut')}
        onPress={async () => {
          await auth.logout();
          router.dismissAll?.();
        }}
      />
    </ScrollView>
  );
}
