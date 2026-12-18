import { useLocalSearchParams } from 'expo-router';
import { DeviceScreen } from '@/features/devices/DevicesScreens';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <DeviceScreen id={id} />;
}
