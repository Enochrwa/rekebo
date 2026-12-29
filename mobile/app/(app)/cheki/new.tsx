import { useLocalSearchParams } from 'expo-router';
import { BookScreen } from '@/features/cheki/Customer';

export default function Screen() {
  const { listing, device } = useLocalSearchParams<{ listing?: string; device?: string }>();
  return <BookScreen listingId={listing} deviceId={device} />;
}
