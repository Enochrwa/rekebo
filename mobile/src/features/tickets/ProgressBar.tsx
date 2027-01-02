import { View } from 'react-native';
import { Seam, useTheme } from '@/ui';
import { progress } from './model';

export function ProgressBar({ status }: { status: string }) {
  const th = useTheme();
  return (
    <View accessible accessibilityRole="progressbar" accessibilityValue={{ min: 0, max: 100, now: Math.round(progress(status) * 100) }}>
      {status === 'cancelled' ? <View style={{ height: 4, borderRadius: 2, backgroundColor: th.danger }} /> : <Seam done={Math.round(progress(status) * 8)} />}
    </View>
  );
}
