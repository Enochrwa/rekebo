import { useLocalSearchParams } from 'expo-router';
import { StartTradeInScreen } from '@/features/tradein/Owner';

export default function Screen() {
  const { device, listing } = useLocalSearchParams<{ device?: string; listing?: string }>();
  return <StartTradeInScreen {...(device ? { deviceId: String(device) } : {})} {...(listing ? { listingId: String(listing) } : {})} />;
}
