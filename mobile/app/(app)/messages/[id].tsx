import { useLocalSearchParams } from 'expo-router';
import { ThreadScreen } from '@/features/conversations/ThreadScreen';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <ThreadScreen side={{}} conversationId={id} />;
}
