import { useLocalSearchParams } from 'expo-router';
import { ScrollView } from 'react-native';
import { ShopDeviceView } from '@/features/devices/RepairDevice';

export default function Screen() {
  const { id, deviceId } = useLocalSearchParams<{ id: string; deviceId: string }>();
  return (
    <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 48 }}>
      <ShopDeviceView businessId={id} deviceId={deviceId} />
    </ScrollView>
  );
}
