import { useLocalSearchParams } from 'expo-router';
import { OrganisationScreen } from '@/features/fleet/Organisation';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <OrganisationScreen id={String(id)} />;
}
