import { useState } from 'react';
import { View } from 'react-native';
import { HILL_BOX, HILL_STRETCH, hillScene } from '@rekebo/design-tokens';
import { useTheme } from './theme';

/** The same horizon as the web (packages/design-tokens/src/hills.ts), drawn with plain Views. */
export function Hills({ seed, height = 120 }: { seed: string; height?: number }) {
  const th = useTheme();
  const [width, setWidth] = useState(0);
  const { sun, layers, trail } = hillScene(seed);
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
      {width > 0 ? stitches(trail.map(([x, y]) => [dx + x * k, dy + y * k]), th.thread) : null}
    </View>
  );
}

/** Running stitches along a path, each one a short turned bar. */
function stitches(points: number[][], colour: string) {
  return points.slice(1).flatMap((to, i) => {
    const [x1, y1] = points[i] as [number, number];
    const [x2, y2] = to as [number, number];
    const length = Math.hypot(x2 - x1, y2 - y1);
    const angle = `${Math.atan2(y2 - y1, x2 - x1)}rad`;
    const count = Math.max(1, Math.floor(length / 14));
    return Array.from({ length: count }, (_, n) => {
      const t = (n + 0.5) / count;
      return <View key={`s${i}-${n}`} style={{ position: 'absolute', left: x1 + (x2 - x1) * t - 4, top: y1 + (y2 - y1) * t - 1.5, width: 8, height: 3, borderRadius: 2, backgroundColor: colour, transform: [{ rotate: angle }] }} />;
    });
  });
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
