import { Link } from 'expo-router';
import { Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useI18n } from '@/lib/i18n';
import { TruthLabel, useTheme } from '@/ui';

export default function Home() {
  const { t } = useI18n();
  const th = useTheme();
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: th.surface }}>
      <View style={{ flex: 1, justifyContent: 'center', padding: 24, gap: 12 }}>
        <Text style={{ fontSize: 36, fontWeight: '700', color: th.primary }}>{t('app.name')}</Text>
        <Text style={{ fontSize: 18, color: th.text }}>{t('home.title')}</Text>
        <Text style={{ color: th.textMuted }}>{t('home.subtitle')}</Text>
        <TruthLabel kind="estimated" label={t('truth.estimated')} />
        <Link href="/account" style={{ color: th.primary, fontSize: 16, fontWeight: '600', paddingVertical: 12 }}>
          {t('nav.account')}
        </Link>
      </View>
    </SafeAreaView>
  );
}
