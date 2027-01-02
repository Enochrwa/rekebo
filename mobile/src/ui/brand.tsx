import { useState } from 'react';
import { View } from 'react-native';
import { PATTERN_BOX, patternScene } from '@rekebo/design-tokens';
import { useTheme } from './theme';

/** The same pattern as the web (packages/design-tokens/src/imigongo.ts): each diamond is a
 *  square view turned 45 degrees. */
export function Pattern({ seed, height = 120 }: { seed: string; height?: number }) {
  const th = useTheme();
  const [width, setWidth] = useState(0);
  const k = Math.max(width / PATTERN_BOX.width, height / PATTERN_BOX.height);
  const dx = (width - PATTERN_BOX.width * k) / 2;
  const dy = (height - PATTERN_BOX.height * k) / 2;
  const tones = [th.muted, ...th.pattern];
  return (
    <View accessibilityElementsHidden importantForAccessibility="no-hide-descendants" onLayout={(e) => setWidth(e.nativeEvent.layout.width)} style={{ height, overflow: 'hidden', backgroundColor: th.muted }}>
      {width > 0
        ? patternScene(seed).map((d, i) => {
            const side = d.r * Math.SQRT2 * k;
            return <View key={i} style={{ position: 'absolute', left: dx + d.cx * k - side / 2, top: dy + d.cy * k - side / 2, width: side, height: side, backgroundColor: tones[d.tone], transform: [{ rotate: '45deg' }] }} />;
          })
        : null}
    </View>
  );
}

/** The ridge: a row of triangles. `done` of `total` are raised. */
export function Seam({ done = 8, total = 8 }: { done?: number; total?: number }) {
  const th = useTheme();
  return (
    <View style={{ flexDirection: 'row', gap: 3 }}>
      {Array.from({ length: total }, (_, i) => (
        <View key={i} style={{ flex: 1, height: 12, overflow: 'hidden', alignItems: 'center' }}>
          <View style={{ position: 'absolute', top: 4, width: 18, height: 18, backgroundColor: i < done ? th.thread : th.border, transform: [{ rotate: '45deg' }] }} />
        </View>
      ))}
    </View>
  );
}
