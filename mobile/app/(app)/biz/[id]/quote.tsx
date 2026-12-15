import { useLocalSearchParams } from 'expo-router';
import { QuoteBuilderScreen } from '@/features/quotes/BuilderScreen';

export default function Screen() {
  const { id, requestId } = useLocalSearchParams<{ id: string; requestId: string }>();
  return <QuoteBuilderScreen businessId={id} requestId={requestId} />;
}
