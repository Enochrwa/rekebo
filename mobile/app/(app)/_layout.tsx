import { Stack } from 'expo-router';
import { useI18n } from '@/lib/i18n';
import { headingFont, useTheme } from '@/ui';

export default function AppLayout() {
  const { t } = useI18n();
  const th = useTheme();
  return (
    <Stack screenOptions={{ headerStyle: { backgroundColor: th.surface }, headerTintColor: th.text, headerTitleStyle: { fontFamily: headingFont, color: th.text }, headerShadowVisible: false, contentStyle: { backgroundColor: th.surface } }}>
      <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
      <Stack.Screen name="s/[slug]" options={{ title: t('mobile.detail.title') }} />
      <Stack.Screen name="outbox" options={{ title: t('outbox.title') }} />
      <Stack.Screen name="requests/index" options={{ title: t('requests.mine') }} />
      <Stack.Screen name="requests/[id]" options={{ title: t('requests.mine') }} />
      <Stack.Screen name="community" options={{ title: t('community.mineTitle') }} />
      <Stack.Screen name="stories/index" options={{ title: t('community.stories') }} />
      <Stack.Screen name="stories/[id]" options={{ title: t('community.stories') }} />
      <Stack.Screen name="biz/[id]/community" options={{ title: t('community.shopTitle') }} />
      <Stack.Screen name="notices" options={{ title: t('notices.title') }} />
      <Stack.Screen name="biz/[id]/requests/index" options={{ title: t('requests.inbox') }} />
      <Stack.Screen name="biz/[id]/requests/[rid]" options={{ title: t('requests.inbox') }} />
      <Stack.Screen name="biz/[id]/quote" options={{ title: t('quotes.sendQuote') }} />
      <Stack.Screen name="biz/[id]/quotes" options={{ title: t('quotes.mine') }} />
      <Stack.Screen name="biz/[id]/walk-in" options={{ title: t('quotes.walkIn.title') }} />
      <Stack.Screen name="biz/[id]/repairs" options={{ title: t('repairs.title') }} />
      <Stack.Screen name="biz/[id]/repair" options={{ title: t('repairs.title') }} />
      <Stack.Screen name="biz/[id]/reviews" options={{ title: t('reviews.title') }} />
      <Stack.Screen name="repairs/index" options={{ title: t('repairs.mine') }} />
      <Stack.Screen name="devices/index" options={{ title: t('passport.title') }} />
      <Stack.Screen name="devices/new" options={{ title: t('passport.form.title') }} />
      <Stack.Screen name="devices/accept" options={{ title: t('passport.accept.title') }} />
      <Stack.Screen name="devices/[id]" options={{ title: t('passport.title') }} />
      <Stack.Screen name="biz/[id]/devices" options={{ title: t('passport.shop.shared') }} />
      <Stack.Screen name="biz/[id]/device" options={{ title: t('passport.shop.title') }} />
      <Stack.Screen name="messages/index" options={{ title: t('chat.title') }} />
      <Stack.Screen name="messages/[id]" options={{ title: t('chat.title') }} />
      <Stack.Screen name="biz/[id]/messages/index" options={{ title: t('chat.title') }} />
      <Stack.Screen name="biz/[id]/messages/[cid]" options={{ title: t('chat.title') }} />
      <Stack.Screen name="dispute" options={{ title: t('disputes.title') }} />
      <Stack.Screen name="technician" options={{ title: t('technician.title') }} />
      <Stack.Screen name="privacy" options={{ title: t('privacy.title') }} />
      <Stack.Screen name="biz/[id]/disputes" options={{ title: t('disputes.shop.title') }} />
      <Stack.Screen name="biz/[id]/dispute" options={{ title: t('disputes.shop.title') }} />
      <Stack.Screen name="biz/[id]/summary" options={{ title: t('summary.title') }} />
      <Stack.Screen name="biz/[id]/team" options={{ title: t('shop.endorse.title') }} />
      <Stack.Screen name="biz/[id]/parts" options={{ title: t('parts.findTitle') }} />
      <Stack.Screen name="biz/[id]/part-orders" options={{ title: t('partOrders.title') }} />
      <Stack.Screen name="biz/[id]/part-asks" options={{ title: t('partOrders.asksTitle') }} />
      <Stack.Screen name="market/index" options={{ title: t('market.title') }} />
      <Stack.Screen name="market/[id]" options={{ title: t('market.title') }} />
      <Stack.Screen name="biz/[id]/sell" options={{ title: t('market.sellTitle') }} />
      <Stack.Screen name="trade-ins/index" options={{ title: t('tradeIn.title') }} />
      <Stack.Screen name="trade-ins/new" options={{ title: t('tradeIn.title') }} />
      <Stack.Screen name="trade-ins/[id]" options={{ title: t('tradeIn.title') }} />
      <Stack.Screen name="biz/[id]/trade-ins" options={{ title: t('tradeIn.shop.title') }} />
      <Stack.Screen name="fleet/index" options={{ title: t('fleet.title') }} />
      <Stack.Screen name="fleet/[id]/index" options={{ title: t('fleet.title') }} />
      <Stack.Screen name="fleet/[id]/requests/[rid]" options={{ title: t('fleet.title') }} />
      <Stack.Screen name="biz/[id]/fleet/index" options={{ title: t('fleet.shop.title') }} />
      <Stack.Screen name="biz/[id]/fleet/[rid]" options={{ title: t('fleet.shop.title') }} />
      <Stack.Screen name="cheki/index" options={{ title: t('cheki.title') }} />
      <Stack.Screen name="cheki/new" options={{ title: t('cheki.title') }} />
      <Stack.Screen name="cheki/inspector" options={{ title: t('cheki.apply.title') }} />
      <Stack.Screen name="cheki/[id]" options={{ title: t('cheki.title') }} />
      <Stack.Screen name="cheki/r/[code]" options={{ title: t('cheki.title') }} />
      <Stack.Screen name="admin/cities" options={{ title: t('admin.nav.cities') }} />
      <Stack.Screen name="admin/payouts" options={{ title: t('admin.nav.payouts') }} />
      <Stack.Screen name="agent/earnings" options={{ title: t('payouts.mine') }} />
      <Stack.Screen name="admin/sauti" options={{ title: t('admin.nav.sauti') }} />
      <Stack.Screen name="this-phone" options={{ title: t('companion.title') }} />
      <Stack.Screen name="admin/cheki" options={{ title: t('admin.nav.cheki') }} />
      <Stack.Screen name="admin/fleet" options={{ title: t('admin.nav.fleet') }} />
      <Stack.Screen name="admin/listings" options={{ title: t('market.adminTitle') }} />
      <Stack.Screen name="advisor" options={{ title: t('advisor.title') }} />
      <Stack.Screen name="biz/[id]/supplier" options={{ title: t('parts.supplierTitle') }} />
      <Stack.Screen name="p/[code]" options={{ title: t('link.passportTitle') }} />
      <Stack.Screen name="t/[code]" options={{ title: t('link.technicianTitle') }} />
      <Stack.Screen name="shared/[token]" options={{ title: t('link.sharedTitle') }} />
      <Stack.Screen name="feed/index" options={{ title: t('social.feedTitle') }} />
      <Stack.Screen name="feed/following" options={{ title: t('social.followingTitle') }} />
      <Stack.Screen name="arrivals/index" options={{ title: t('arrivals.title') }} />
      <Stack.Screen name="arrivals/mine" options={{ title: t('arrivals.mineTitle') }} />
      <Stack.Screen name="arrivals/[id]" options={{ title: t('arrivals.title') }} />
      <Stack.Screen name="biz/[id]/arrivals" options={{ title: t('arrivals.shop.title') }} />
      <Stack.Screen name="feed/offers" options={{ title: t('social.offersTitle') }} />
      <Stack.Screen name="biz/[id]/posts" options={{ title: t('social.posts.title') }} />
      <Stack.Screen name="qr" options={{ title: t('mobile.qr.title') }} />
      <Stack.Screen name="biz/[id]/index" options={{ title: t('mobile.catalogue.title') }} />
      <Stack.Screen name="biz/[id]/item" options={{ title: t('mobile.item.screen') }} />
      <Stack.Screen name="biz/[id]/template" options={{ title: t('mobile.template.title') }} />
      <Stack.Screen name="biz/[id]/verification" options={{ title: t('mobile.verification.title') }} />
      <Stack.Screen name="agent/onboard" options={{ title: t('mobile.agent.onboard') }} />
      <Stack.Screen name="agent/[id]/index" options={{ title: t('mobile.agent.shopTitle') }} />
      <Stack.Screen name="agent/[id]/template" options={{ title: t('mobile.template.title') }} />
    </Stack>
  );
}
