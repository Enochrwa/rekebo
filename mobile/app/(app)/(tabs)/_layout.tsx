import MaterialCommunityIcons from '@expo/vector-icons/MaterialCommunityIcons';
import { Tabs } from 'expo-router';
import type { ComponentProps } from 'react';
import { useAuthState } from '@/auth/auth-provider';
import { isAgentUser } from '@/features/agent/AgentHomeScreen';
import { useUnreadMessages } from '@/features/conversations/api';
import { useShopBadge } from '@/features/shop/shop-mode';
import { useI18n } from '@/lib/i18n';
import { headingFont, useTheme } from '@/ui';

export default function TabsLayout() {
  const { t } = useI18n();
  const th = useTheme();
  const { user } = useAuthState();
  const agent = isAgentUser(user?.roles);
  const unread = useUnreadMessages();
  const shopBadge = useShopBadge();
  const icon = (name: ComponentProps<typeof MaterialCommunityIcons>['name']) =>
    function TabIcon({ focused, size }: { focused: boolean; size: number }) {
      return <MaterialCommunityIcons name={name} color={focused ? th.primary : th.textMuted} size={size} />;
    };
  return (
    <Tabs screenOptions={{ tabBarActiveTintColor: th.primary, tabBarInactiveTintColor: th.textMuted, headerStyle: { backgroundColor: th.surface }, headerTitleStyle: { fontFamily: headingFont, color: th.text }, tabBarLabelStyle: { fontSize: 13 }, tabBarStyle: { minHeight: 64, backgroundColor: th.card, borderTopColor: th.border }, sceneStyle: { backgroundColor: th.surface } }}>
      <Tabs.Screen name="index" options={{ title: t('mobile.tabs.home'), headerShown: false, tabBarIcon: icon('home-variant'), ...(unread > 0 ? { tabBarBadge: unread } : {}) }} />
      <Tabs.Screen name="request" options={{ title: t('mobile.tabs.request'), tabBarIcon: icon('needle') }} />
      <Tabs.Screen name="find" options={{ title: t('mobile.tabs.find'), tabBarIcon: icon('map-marker-radius') }} />
      <Tabs.Screen name="dashboard" options={{ title: t('mobile.tabs.shops'), tabBarIcon: icon('storefront'), ...(shopBadge > 0 ? { tabBarBadge: shopBadge } : {}) }} />
      <Tabs.Screen name="field" options={{ title: t('mobile.tabs.field'), tabBarIcon: icon('walk'), href: agent ? undefined : null }} />
      <Tabs.Screen name="account" options={{ title: t('account.title'), tabBarIcon: icon('account-circle') }} />
    </Tabs>
  );
}
