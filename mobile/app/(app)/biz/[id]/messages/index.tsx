import { useLocalSearchParams } from 'expo-router';
import { InboxScreen } from '@/features/conversations/InboxScreen';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <InboxScreen side={{ businessId: id }} />;
}
