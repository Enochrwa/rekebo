/**
 * The Rekebo pattern, after imigongo, the raised geometric wall art of eastern Rwanda: nested
 * diamonds, mirrored, drawn from a seed (a shop slug, a device code). The same seed gives the same
 * pattern on web and mobile, so every shop has its own cover with no photo and no download.
 * The box is 400 x 160. Every shape is a square diamond, so plain native views can draw it.
 */
export const PATTERN_BOX = { width: 400, height: 160 } as const;

export interface Diamond {
  cx: number;
  cy: number;
  /** Centre to point. */
  r: number;
  /** 0 is the ground colour; 1 to 3 are the pattern colours. */
  tone: 0 | 1 | 2 | 3;
}

export function patternScene(seed: string): Diamond[] {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i++) h = Math.imul(h ^ seed.charCodeAt(i), 16777619) >>> 0;
  const next = (n: number) => {
    h = (Math.imul(h, 1664525) + 1013904223) >>> 0;
    return Math.floor((h / 4294967296) * n);
  };
  const orders = [
    [1, 0, 2],
    [2, 0, 1],
    [3, 0, 1],
    [1, 0, 3],
    [2, 0, 3],
    [3, 0, 2],
    [1, 2, 3],
    [3, 2, 1],
  ] as const;
  const out: Diamond[] = [];
  // Half-drop diamonds first, so the large ones sit on top of them.
  const between = (1 + next(3)) as 1 | 2 | 3;
  for (let x = 0; x <= 400; x += 80) out.push({ cx: x, cy: 80, r: 18 + 4 * next(3), tone: between });
  for (let row = 0; row < 2; row++) {
    // Three columns are chosen and two are their mirror image.
    const half = [0, 1, 2].map(() => ({ tones: orders[next(orders.length)]!, core: 10 + 3 * next(3) }));
    [0, 1, 2, 1, 0].forEach((pick, col) => {
      const { tones, core } = half[pick]!;
      const at = { cx: col * 80 + 40, cy: row * 80 + 40 };
      [40, 27, core].forEach((r, layer) => out.push({ ...at, r, tone: tones[layer]! }));
    });
  }
  return out;
}
