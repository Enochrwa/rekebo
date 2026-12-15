import { useLocalSearchParams } from 'expo-router';
import { WalkInScreen } from '@/features/quotes/WalkInScreen';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <WalkInScreen businessId={id} />;
}
