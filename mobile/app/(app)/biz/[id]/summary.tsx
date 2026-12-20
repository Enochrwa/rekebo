import { useLocalSearchParams } from 'expo-router';
import { SummaryScreen } from '@/features/summary/SummaryScreen';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <SummaryScreen businessId={String(id)} />;
}
