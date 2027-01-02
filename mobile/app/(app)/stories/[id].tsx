import { useLocalSearchParams } from 'expo-router';
import { StoryScreen } from '@/features/community/StoriesScreen';

export default function Story() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <StoryScreen id={String(id)} />;
}
