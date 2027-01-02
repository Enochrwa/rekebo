import { useRef, useState } from 'react';
import { Image, Text, View } from 'react-native';
import { useI18n } from '@/lib/i18n';
import { useTheme } from '@/ui';

interface Photo { url: string }

const clamp = (v: number) => Math.min(100, Math.max(0, v));

/** Unpick to compare: drag the seam across. A screen reader moves it in steps of ten. */
export function Compare({ before, after }: { before: Photo; after: Photo }) {
  const { t } = useI18n();
  const th = useTheme();
  const [at, setAt] = useState(50);
  const [width, setWidth] = useState(0);
  const from = useRef({ x: 0, y: 0, at: 50 });
  const name = (label: string, side: 'left' | 'right') => (
    <Text style={{ position: 'absolute', bottom: 8, [side]: 8, backgroundColor: th.card, color: th.text, paddingHorizontal: 10, paddingVertical: 4, borderRadius: 8, fontWeight: '600' }}>{label}</Text>
  );
  return (
    <View
      onTouchStart={(e) => {
        from.current = { x: e.nativeEvent.pageX, y: e.nativeEvent.pageY, at };
      }}
      // Only a sideways drag is taken, so the page still scrolls.
      onMoveShouldSetResponder={(e) => {
        const dx = Math.abs(e.nativeEvent.pageX - from.current.x);
        return dx > 4 && dx > Math.abs(e.nativeEvent.pageY - from.current.y);
      }}
      onResponderMove={(e) => {
        if (width > 0) setAt(clamp(from.current.at + ((e.nativeEvent.pageX - from.current.x) / width) * 100));
      }}
      onResponderTerminationRequest={() => false}
      testID="compare"
      accessible
      accessibilityRole="adjustable"
      accessibilityLabel={t('community.compare')}
      accessibilityValue={{ min: 0, max: 100, now: Math.round(at) }}
      accessibilityActions={[{ name: 'increment' }, { name: 'decrement' }]}
      onAccessibilityAction={(e) => setAt((v) => clamp(v + (e.nativeEvent.actionName === 'increment' ? 10 : -10)))}
      onLayout={(e) => setWidth(e.nativeEvent.layout.width)}
      style={{ width: '100%', aspectRatio: 3 / 4, overflow: 'hidden', borderRadius: 18, borderBottomRightRadius: 4, backgroundColor: th.muted }}
    >
      <Image source={{ uri: after.url }} style={{ position: 'absolute', width: '100%', height: '100%' }} />
      {name(t('community.after'), 'right')}
      <View style={{ position: 'absolute', left: 0, top: 0, bottom: 0, width: (width * at) / 100, overflow: 'hidden' }}>
        <Image source={{ uri: before.url }} style={{ width, height: '100%' }} />
        {name(t('community.before'), 'left')}
      </View>
      <View pointerEvents="none" style={{ position: 'absolute', top: 0, bottom: 0, left: (width * at) / 100 - 2, justifyContent: 'space-evenly' }}>
        {Array.from({ length: 16 }, (_, i) => <View key={i} style={{ width: 4, height: 14, borderRadius: 2, backgroundColor: th.thread }} />)}
      </View>
    </View>
  );
}
