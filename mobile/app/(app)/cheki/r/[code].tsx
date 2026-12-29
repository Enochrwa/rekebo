import { useLocalSearchParams } from 'expo-router';
import { PublicReportScreen } from '@/features/cheki/Customer';

export default function Screen() {
  const { code } = useLocalSearchParams<{ code: string }>();
  return <PublicReportScreen code={String(code)} />;
}
