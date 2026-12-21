import { Link } from 'expo-router';
import { ScrollView, Text } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { UpdateAvailableBanner } from '@/lib/client-config';
import { ClaimsCard } from '@/features/claims/ClaimsCard';
import { useUnreadMessages } from '@/features/conversations/api';
import { useI18n } from '@/lib/i18n';
import { useOutbox } from '@/lib/outbox-provider';
import { TruthLabel, useTheme } from '@/ui';

export default function Home() {
  const { t } = useI18n();
  const th = useTheme();
  const unread = useUnreadMessages();
  const box = useOutbox();
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: th.surface }}>
      <ScrollView contentContainerStyle={{ flexGrow: 1, justifyContent: 'center', padding: 24, gap: 12 }}>
        <ClaimsCard />
        <UpdateAvailableBanner />
        <Text style={{ fontSize: 36, fontWeight: '700', color: th.primary }}>{t('app.name')}</Text>
        <Text style={{ fontSize: 18, color: th.text }}>{t('home.title')}</Text>
        <Text style={{ color: th.textMuted }}>{t('home.subtitle')}</Text>
        <TruthLabel kind="estimated" label={t('truth.estimated')} />
        <Link href={'/request' as never} style={{ color: th.primary, fontSize: 16, fontWeight: '600', paddingVertical: 12 }}>
          {t('requests.title')}
        </Link>
        <Link href={'/messages' as never} style={{ color: th.primary, fontSize: 16, fontWeight: '600', paddingVertical: 12 }}>
          {unread > 0 ? `${t('chat.title')} (${unread})` : t('chat.title')}
        </Link>
        {box.items.length > 0 ? (
          <Link href={'/outbox' as never} style={{ color: th.primary, fontSize: 16, fontWeight: '600', paddingVertical: 12 }} testID="home-open-outbox">
            {t('outbox.link', { n: box.waiting })}
          </Link>
        ) : null}
        <Link href={'/notices' as never} style={{ color: th.primary, fontSize: 16, fontWeight: '600', paddingVertical: 12 }}>
          {t('notices.title')}
        </Link>
        <Link href="/find" style={{ color: th.primary, fontSize: 16, fontWeight: '600', paddingVertical: 12 }}>
          {t('mobile.tabs.find')}
        </Link>
        <Link href="/account" style={{ color: th.primary, fontSize: 16, fontWeight: '600', paddingVertical: 12 }}>
          {t('nav.account')}
        </Link>
      </ScrollView>
    </SafeAreaView>
  );
}
