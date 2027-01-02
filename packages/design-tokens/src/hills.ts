/**
 * The Rekebo horizon: hills drawn from a seed (a shop slug, a device code). The same seed gives the
 * same landscape on web and mobile, so every shop has its own cover with no photo and no download.
 * The box is 400 x 160. Each layer is a row of circles standing on a solid base.
 */
export const HILL_BOX = { width: 400, height: 160 } as const;
/** Circles are widened by this much, so they read as long hills and not as clouds. */
export const HILL_STRETCH = 2;
export interface Hill {
  cx: number;
  cy: number;
  r: number;
}
export interface HillScene {
  sun: Hill;
  layers: { base: number; hills: Hill[] }[];
  /** The mending path: a stitched way from the foot of the hills up towards the sun. */
  trail: [number, number][];
}

export function hillScene(seed: string): HillScene {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i++) h = Math.imul(h ^ seed.charCodeAt(i), 16777619) >>> 0;
  const next = (min: number, max: number) => {
    h = (Math.imul(h, 1664525) + 1013904223) >>> 0;
    return min + Math.floor((h / 4294967296) * (max - min + 1));
  };
  const sun = { cx: next(250, 350), cy: next(30, 48), r: 18 };
  const layers = [72, 100, 128].map((top, i) => {
    const hills: Hill[] = [];
    for (let x = next(-40, 20); x < 440; x += next(150, 240)) {
      const r = next(80, 140) - i * 8;
      hills.push({ cx: x, cy: top + r - next(0, 30), r });
    }
    return { base: top + 26, hills };
  });
  // Drawn last, so a seed's hills stay where they were before there was a path.
  const start = next(40, 170);
  const trail = [0, 1, 2, 3, 4].map((i): [number, number] => {
    const sway = i > 0 && i < 4 ? next(-34, 34) : 0;
    return [Math.round(start + ((sun.cx - start) * i) / 4) + sway, Math.round(156 - 18.5 * i)];
  });
  return { sun, layers, trail };
}
