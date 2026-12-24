import { useLocalSearchParams } from 'expo-router';
import { PartOrdersScreen } from '@/features/parts/Orders';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <PartOrdersScreen businessId={String(id)} />;
}
