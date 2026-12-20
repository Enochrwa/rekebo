import { useLocalSearchParams } from 'expo-router';
import { PublicPassportScreen } from '@/features/links/PublicLinkScreens';

export default function Screen() {
  const { code } = useLocalSearchParams<{ code: string }>();
  return <PublicPassportScreen code={String(code)} />;
}
