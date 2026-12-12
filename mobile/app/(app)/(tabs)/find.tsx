import { useRouter } from 'expo-router';
import { View } from 'react-native';
import { FindScreen } from '@/features/find/FindScreen';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Button } from '@/ui';

export default function Find() {
  const { t } = useI18n();
  const router = useRouter();
  return (
    <View style={{ flex: 1 }}>
      <FindScreen />
      <View style={{ padding: 8 }}>
        <Button title={t('mobile.qr.title')} variant="secondary" onPress={() => push(router, '/qr')} testID="open-qr" />
      </View>
    </View>
  );
}
