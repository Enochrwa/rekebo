import { useLocalSearchParams } from 'expo-router';
import { SharedPassportScreen } from '@/features/links/PublicLinkScreens';

export default function Screen() {
  const { token } = useLocalSearchParams<{ token: string }>();
  return <SharedPassportScreen token={String(token)} />;
}
