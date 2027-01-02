import { Link } from 'expo-router';
import { ScrollView, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { UpdateAvailableBanner } from '@/lib/client-config';
import { ClaimsCard } from '@/features/claims/ClaimsCard';
import { useUnreadMessages } from '@/features/conversations/api';
import { HomeNow } from '@/features/home/HomeNow';
import { useI18n } from '@/lib/i18n';
import { useOutbox } from '@/lib/outbox-provider';
import { headingFont, Pattern, relief, useTheme } from '@/ui';

export default function Home() {
  const { t } = useI18n();
  const th = useTheme();
  const unread = useUnreadMessages();
  const box = useOutbox();
  const rows: { href: string; title: string; testID?: string }[] = [
    { href: '/messages', title: unread > 0 ? `${t('chat.title')} (${unread})` : t('chat.title') },
    ...(box.items.length > 0 ? [{ href: '/outbox', title: t('outbox.link', { n: box.waiting }), testID: 'home-open-outbox' }] : []),
    { href: '/notices', title: t('notices.title') },
  ];
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: th.surface }}>
      <ScrollView contentContainerStyle={{ flexGrow: 1 }}>
        <View style={{ padding: 24, gap: 14 }}>
          <ClaimsCard />
          <UpdateAvailableBanner />
          <Text style={{ fontFamily: headingFont, fontSize: 20, color: th.textMuted }}>{t('app.name')}</Text>
          <Text accessibilityRole="header" style={{ fontFamily: headingFont, fontSize: 40, lineHeight: 44, color: th.text }}>{t('home.title')}</Text>
          <Text style={{ fontSize: 16, color: th.textMuted }}>{t('home.subtitle')}</Text>
          <Link href={'/request' as never} style={[relief, { backgroundColor: th.fill, color: th.onPrimary, fontSize: 17, fontWeight: '600', textAlign: 'center', paddingVertical: 18, overflow: 'hidden' }]}>
            {t('requests.title')}
          </Link>
          <HomeNow />
          {rows.map((r) => (
            <Link key={r.href} href={r.href as never} testID={r.testID} style={[relief, { borderWidth: 1, borderColor: th.border, backgroundColor: th.card, color: th.text, fontSize: 16, fontWeight: '600', padding: 16, overflow: 'hidden' }]}>
              {r.title}
            </Link>
          ))}
        </View>
        <View style={{ flex: 1, justifyContent: 'flex-end' }}>
          <Pattern seed="rekebo" height={160} />
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}
