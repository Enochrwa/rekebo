import { useLocalSearchParams } from 'expo-router';
import { PublicTechnicianScreen } from '@/features/links/PublicLinkScreens';

export default function Screen() {
  const { code } = useLocalSearchParams<{ code: string }>();
  return <PublicTechnicianScreen code={String(code)} />;
}
