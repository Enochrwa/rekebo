import { View } from 'react-native';
import { useTheme } from '@/ui';
import { progress } from './model';

export function ProgressBar({ status }: { status: string }) {
  const th = useTheme();
  return (
    <View accessibilityRole="progressbar" accessibilityValue={{ min: 0, max: 100, now: Math.round(progress(status) * 100) }} style={{ height: 8, borderRadius: 4, backgroundColor: th.border, overflow: 'hidden' }}>
      <View style={{ width: `${Math.round(progress(status) * 100)}%`, height: 8, backgroundColor: status === 'cancelled' ? th.danger : th.primary }} />
    </View>
  );
}
