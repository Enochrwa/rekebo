import { useLocalSearchParams } from 'expo-router';
import { MyDisputeScreen } from '@/features/disputes/DisputeScreens';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <MyDisputeScreen id={String(id)} />;
}
