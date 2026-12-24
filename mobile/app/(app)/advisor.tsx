import { useLocalSearchParams } from 'expo-router';
import { ScrollView } from 'react-native';
import { Advisor } from '@/features/advisor/Advisor';
import { useTheme } from '@/ui';

export default function Screen() {
  const { device } = useLocalSearchParams<{ device?: string }>();
  const th = useTheme();
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      <Advisor {...(device ? { deviceId: String(device) } : {})} />
    </ScrollView>
  );
}
