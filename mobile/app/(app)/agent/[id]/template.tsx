import { useLocalSearchParams } from 'expo-router';
import { TemplateFlowScreen } from '@/features/shop/TemplateFlowScreen';

export default function Route() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <TemplateFlowScreen businessId={String(id)} agent />;
}
