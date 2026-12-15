import { useLocalSearchParams } from 'expo-router';
import { ShopQuotesScreen } from '@/features/quotes/ShopQuotesScreen';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <ShopQuotesScreen businessId={id} />;
}
