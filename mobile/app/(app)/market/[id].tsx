import { useLocalSearchParams } from 'expo-router';
import { ListingScreen } from '@/features/market/Detail';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <ListingScreen id={String(id)} />;
}
