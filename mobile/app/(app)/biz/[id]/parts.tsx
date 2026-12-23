import { useLocalSearchParams } from 'expo-router';
import { PartsRadarScreen } from '@/features/parts/Radar';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <PartsRadarScreen businessId={String(id)} />;
}
