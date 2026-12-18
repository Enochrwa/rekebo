import { useLocalSearchParams } from 'expo-router';
import { ShopSharedDevicesScreen } from '@/features/devices/RepairDevice';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <ShopSharedDevicesScreen businessId={id} />;
}
