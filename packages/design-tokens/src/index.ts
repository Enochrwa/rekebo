/**
 * Rekebo design tokens — the single source of truth for web (Tailwind v4 theme) and mobile
 * (React Native theme). Palette values are PLACEHOLDERS until the designer delivers the brand
 * identity (S0 long-lead L-10); the STRUCTURE is frozen: renaming a token is a breaking change.
 */
export const color = {
  teal: {
    50: '#E6F4F4', 100: '#C2E4E5', 200: '#8FCBCD', 300: '#5BB1B4', 400: '#2F979B',
    500: '#167C82', 600: '#0F5C63', 700: '#0B484E', 800: '#083539', 900: '#052326',
  },
  leaf: {
    50: '#EFF8EA', 100: '#D8EDCD', 300: '#9BD083', 500: '#5FA848', 600: '#3F8A2C',
    700: '#2F6B21', 900: '#173612',
  },
  gold: {
    50: '#FFF8E1', 100: '#FFEDB3', 300: '#FFD04D', 500: '#F2A900', 600: '#C98700', 700: '#9C6800',
  },
  gray: {
    0: '#FFFFFF', 50: '#F7F8F8', 100: '#EEF0F0', 200: '#DDE1E1', 300: '#C2C8C8',
    400: '#98A0A0', 500: '#6F7878', 600: '#535B5B', 700: '#3C4343', 800: '#262B2B', 900: '#141717',
  },
  success: '#2F8F46', warning: '#C98700', danger: '#C23B31', info: '#1F6FB2',
} as const;

/** Truth Labels (business doc §6.2): every health/price/rating shows how we know it. */
export const truthLabel = {
  measured: { fg: '#0B484E', bg: '#C2E4E5' },
  inspected: { fg: '#2F6B21', bg: '#D8EDCD' },
  reported: { fg: '#535B5B', bg: '#EEF0F0' },
  manufacturer: { fg: '#1F4E79', bg: '#DCEAF7' },
  estimated: { fg: '#7A5200', bg: '#FFEDB3' },
} as const;

/** 4-pt grid. */
export const space = { 0: 0, 1: 4, 2: 8, 3: 12, 4: 16, 5: 20, 6: 24, 8: 32, 10: 40, 12: 48, 16: 64 } as const;
export const radius = { sm: 6, md: 10, lg: 16, xl: 24, full: 9999 } as const;
export const fontSize = {
  xs: 12, sm: 14, base: 16, lg: 18, xl: 20, '2xl': 24, '3xl': 30, '4xl': 36,
} as const;
export const lineHeight = { tight: 1.2, normal: 1.5 } as const;
/** Minimum touch target (px / dp). */
export const touchTarget = 48;
export const motion = { fast: 120, base: 200, slow: 320 } as const;

export const tokens = { color, truthLabel, space, radius, fontSize, lineHeight, touchTarget, motion };
export type Tokens = typeof tokens;
