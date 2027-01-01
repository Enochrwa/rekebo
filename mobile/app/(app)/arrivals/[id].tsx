import { useLocalSearchParams } from 'expo-router';
import { DetailScreen } from '@/features/arrivals/DetailScreen';

export default function Arrival() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <DetailScreen id={String(id)} />;
}
