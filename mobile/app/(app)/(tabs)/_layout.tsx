import { Tabs } from 'expo-router';
import { useAuthState } from '@/auth/auth-provider';
import { isAgentUser } from '@/features/agent/AgentHomeScreen';
import { useUnreadMessages } from '@/features/conversations/api';
//DEL from '@/features/agent/AgentHomeScreen';
import { useShopBadge } from '@/features/shop/shop-mode';
import { useI18n } from '@/lib/i18n';
import { useTheme } from '@/ui';

export default function TabsLayout() {
  const { t } = useI18n();
  const th = useTheme();
  const { user } = useAuthState();
  const agent = isAgentUser(user?.roles);
  const unread = useUnreadMessages();
  const shopBadge = useShopBadge();
  return (
    <Tabs screenOptions={{ tabBarActiveTintColor: th.primary, tabBarLabelStyle: { fontSize: 13 }, tabBarStyle: { minHeight: 56 } }}>
      <Tabs.Screen name="index" options={{ title: t('mobile.tabs.home'), headerShown: false, tabBarIcon: () => null, ...(unread > 0 ? { tabBarBadge: unread } : {}) }} />
      <Tabs.Screen name="request" options={{ title: t('mobile.tabs.request'), tabBarIcon: () => null }} />
      <Tabs.Screen name="find" options={{ title: t('mobile.tabs.find'), tabBarIcon: () => null }} />
      <Tabs.Screen name="dashboard" options={{ title: t('mobile.tabs.shops'), tabBarIcon: () => null, ...(shopBadge > 0 ? { tabBarBadge: shopBadge } : {}) }} />
      <Tabs.Screen name="field" options={{ title: t('mobile.tabs.field'), tabBarIcon: () => null, href: agent ? undefined : null }} />
      <Tabs.Screen name="account" options={{ title: t('account.title'), tabBarIcon: () => null }} />
    </Tabs>
  );
}
