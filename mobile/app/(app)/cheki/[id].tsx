import { useLocalSearchParams } from 'expo-router';
import { InspectionScreen } from '@/features/cheki/Detail';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <InspectionScreen id={String(id)} />;
}
