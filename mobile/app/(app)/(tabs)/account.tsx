import { useFlags } from '@/lib/client-config';
import { canModerateListings } from '@/features/market/AdminListings';
import { canManageSuppliers } from '@/features/parts/AdminSuppliers';
import { canManageBilling } from '@/features/billing/AdminPayments';
import { useRouter } from 'expo-router';
import { Linking, ScrollView } from 'react-native';
import { useAuthManager, useAuthState } from '@/auth/auth-provider';
import { canCurate } from '@/features/care/Curation';
import { ClaimsCard } from '@/features/claims/ClaimsCard';
import { ConsentsSection } from '@/account/ConsentsSection';
import { ProfileSection } from '@/account/ProfileSection';
import { SessionsSection } from '@/account/SessionsSection';
import { useI18n } from '@/lib/i18n';
import { useOutbox } from '@/lib/outbox-provider';
import { SecuritySection } from '@/features/security/Mfa';
import { PushSection } from '@/lib/push/PushPrompt';
import { unregisterPush } from '@/lib/push/registration';
import { push } from '@/lib/nav';
import { Button, useTheme } from '@/ui';
import { webBaseUrl } from '@/lib/api';

const WEB = webBaseUrl();

export default function Account() {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const box = useOutbox();
  const { user } = useAuthState();
  const { companionProbe, feed } = useFlags();
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 24, gap: 28, paddingBottom: 64 }} keyboardShouldPersistTaps="handled">
      <ClaimsCard />
      <ProfileSection />
      <ConsentsSection />
      <PushSection />
      <SecuritySection />
      <SessionsSection />
      {box.items.length > 0 ? <Button variant="secondary" title={t('outbox.link', { n: box.waiting })} onPress={() => push(router, '/outbox')} testID="account-open-outbox" /> : null}
      {feed ? <Button variant="secondary" title={t('arrivals.title')} onPress={() => push(router, '/arrivals')} testID="account-open-arrivals" /> : null}
      {feed ? <Button variant="secondary" title={t('community.stories')} onPress={() => push(router, '/stories')} testID="account-open-stories" /> : null}
      {feed ? <Button variant="secondary" title={t('community.mineTitle')} onPress={() => push(router, '/community')} testID="account-open-community" /> : null}
      {feed ? <Button variant="secondary" title={t('social.feedTitle')} onPress={() => push(router, '/feed')} testID="account-open-feed" /> : null}
      <Button variant="secondary" title={t('passport.title')} onPress={() => push(router, '/devices')} testID="account-open-devices" />
      <Button variant="secondary" title={t('market.browse')} onPress={() => push(router, '/market')} testID="account-open-market" />
      <Button variant="secondary" title={t('tradeIn.title')} onPress={() => push(router, '/trade-ins')} testID="account-open-trade-ins" />
      <Button variant="secondary" title={t('fleet.title')} onPress={() => push(router, '/fleet')} testID="account-open-fleet" />
      <Button variant="secondary" title={t('cheki.title')} onPress={() => push(router, '/cheki')} testID="account-open-cheki" />
      <Button variant="secondary" title={t('technician.link')} onPress={() => push(router, '/technician')} testID="open-technician" />
      <Button variant="secondary" title={t('privacy.link')} onPress={() => push(router, '/privacy')} testID="open-privacy" />
      {companionProbe ? <Button variant="secondary" title={t('companion.title')} onPress={() => push(router, '/this-phone')} testID="open-this-phone" /> : null}
      {canModerateListings(user?.roles) ? <Button variant="secondary" title={t('admin.nav.sauti')} onPress={() => push(router, '/admin/sauti')} testID="open-sauti" /> : null}
      {canCurate(user?.roles) ? <Button variant="secondary" title={t('care.admin.title')} onPress={() => push(router, '/admin/models')} testID="open-curation" /> : null}
      {canManageBilling(user?.roles) ? <Button variant="secondary" title={t('billing.admin.queue')} onPress={() => push(router, '/admin/billing')} testID="open-payments" /> : null}
      {canManageBilling(user?.roles) ? <Button variant="secondary" title={t('commission.admin.title')} onPress={() => push(router, '/admin/commission')} testID="open-commission" /> : null}
      {canManageSuppliers(user?.roles) ? <Button variant="secondary" title={t('admin.nav.suppliers')} onPress={() => push(router, '/admin/suppliers')} testID="open-suppliers" /> : null}
      {canModerateListings(user?.roles) ? <Button variant="secondary" title={t('admin.nav.listings')} onPress={() => push(router, '/admin/listings')} testID="open-listings" /> : null}
      {canModerateListings(user?.roles) ? <Button variant="secondary" title={t('admin.nav.fleet')} onPress={() => push(router, '/admin/fleet')} testID="open-admin-fleet" /> : null}
      {canModerateListings(user?.roles) ? <Button variant="secondary" title={t('admin.nav.cities')} onPress={() => push(router, '/admin/cities')} testID="open-cities" /> : null}
      {canManageBilling(user?.roles) ? <Button variant="secondary" title={t('admin.nav.payouts')} onPress={() => push(router, '/admin/payouts')} testID="open-agent-payouts" /> : null}
      {canModerateListings(user?.roles) ? <Button variant="secondary" title={t('admin.nav.cheki')} onPress={() => push(router, '/admin/cheki')} testID="open-admin-cheki" /> : null}
      {(['privacy', 'terms'] as const).map((doc) => (
        <Button key={doc} variant="ghost" title={t(`legal.${doc}.title`)} onPress={() => void Linking.openURL(`${WEB}/legal/${doc}`)} testID={`legal-${doc}`} />
      ))}
      <Button
        variant="secondary"
        title={t('auth.signOut')}
        onPress={async () => {
          // Stop alerts for this phone first; a failure here never blocks signing out.
          await unregisterPush(auth).catch(() => undefined);
          await auth.logout();
          router.dismissAll?.();
        }}
      />
    </ScrollView>
  );
}
