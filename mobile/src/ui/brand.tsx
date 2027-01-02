import { useState } from 'react';
import { View } from 'react-native';
import { HILL_BOX, HILL_STRETCH, hillScene } from '@rekebo/design-tokens';
import { useTheme } from './theme';

/** The same horizon as the web (packages/design-tokens/src/hills.ts), drawn with plain Views. */
export function Hills({ seed, height = 120 }: { seed: string; height?: number }) {
  const th = useTheme();
  const [width, setWidth] = useState(0);
  const { sun, layers } = hillScene(seed);
  const k = Math.max(width / HILL_BOX.width, height / HILL_BOX.height);
  const dx = (width - HILL_BOX.width * k) / 2;
  const dy = height - HILL_BOX.height * k;
  const dot = (h: { cx: number; cy: number; r: number }, fill: string, key: number | string, stretch = true) => (
    <View key={key} style={{ position: 'absolute', left: dx + (h.cx - h.r) * k, top: dy + (h.cy - h.r) * k, width: h.r * 2 * k, height: h.r * 2 * k, borderRadius: h.r * k, backgroundColor: fill, transform: stretch ? [{ scaleX: HILL_STRETCH }] : undefined }} />
  );
  return (
    <View accessibilityElementsHidden importantForAccessibility="no-hide-descendants" onLayout={(e) => setWidth(e.nativeEvent.layout.width)} style={{ height, overflow: 'hidden' }}>
      {width > 0 ? dot(sun, th.gold, 'sun', false) : null}
      {width > 0
        ? layers.map((l, i) => (
            <View key={i} style={{ position: 'absolute', left: 0, right: 0, top: 0, bottom: 0 }}>
              {l.hills.map((h) => dot(h, th.hills[i]!, h.cx))}
              <View style={{ position: 'absolute', left: 0, right: 0, bottom: 0, top: dy + l.base * k, backgroundColor: th.hills[i] }} />
            </View>
          ))
        : null}
    </View>
  );
}

/** The seam: a row of thread stitches. `done` of `total` are sewn. */
export function Seam({ done = 8, total = 8 }: { done?: number; total?: number }) {
  const th = useTheme();
  return (
    <View style={{ flexDirection: 'row', gap: 8 }}>
      {Array.from({ length: total }, (_, i) => (
        <View key={i} style={{ flex: 1, height: 4, borderRadius: 2, backgroundColor: i < done ? th.thread : th.border }} />
      ))}
    </View>
  );
}
