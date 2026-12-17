import { useLocalSearchParams } from 'expo-router';
import { ThreadScreen } from '@/features/conversations/ThreadScreen';

export default function Screen() {
  const { id, cid } = useLocalSearchParams<{ id: string; cid: string }>();
  return <ThreadScreen side={{ businessId: id }} conversationId={cid} />;
}
