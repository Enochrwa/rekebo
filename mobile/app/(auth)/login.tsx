import { SafeAreaView } from 'react-native-safe-area-context';
import { LoginFlow } from '@/auth/LoginFlow';
import { useTheme } from '@/ui';

export default function LoginScreen() {
  const th = useTheme();
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: th.surface }}>
      <LoginFlow />
    </SafeAreaView>
  );
}
