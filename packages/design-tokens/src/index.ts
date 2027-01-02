/**
 * Rekebo design tokens — the single source of truth for web (Tailwind v4 theme) and mobile
 * (React Native theme). Palette values are the Ubudozi identity (docs/architecture/design-system.md); the STRUCTURE is frozen: renaming a token is a breaking change.
 */
export const color = {
  // "teal" is the brand scale. The name is kept because renaming a token is a breaking change.
  teal: {
    50: '#EEF3FA',
    100: '#DCE5F6',
    200: '#B9C8EC',
    300: '#9DB1EA',
    400: '#6C85CC',
    500: '#3A5BB0',
    600: '#14213D',
    700: '#0E1830',
    800: '#0B1326',
    900: '#080E1D',
  },
  leaf: {
    50: '#EAF7F0',
    100: '#CFEBDC',
    300: '#7FD0A6',
    500: '#249C65',
    600: '#17794C',
    700: '#115C39',
    900: '#08301E',
  },
  gold: {
    50: '#FFF8E6',
    100: '#FFEDB8',
    300: '#FFD04D',
    500: '#F2A900',
    600: '#B87700',
    700: '#8A5A00',
  },
  /** The stitch. One path per screen, never a second button colour. */
  thread: { 50: '#FFF0F3', 300: '#FF8FA8', 500: '#E8456B', 600: '#C52A51' },
  gray: {
    0: '#FFFFFF',
    50: '#F7F9FC',
    100: '#EEF1F7',
    200: '#DCE2ED',
    300: '#BFC7D8',
    400: '#8E98AE',
    500: '#68728A',
    600: '#55617A',
    700: '#3A4560',
    800: '#222C47',
    900: '#14213D',
  },
  success: '#2F8F46',
  warning: '#C98700',
  danger: '#C23B31',
  info: '#1F6FB2',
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
export const space = {
  0: 0,
  1: 4,
  2: 8,
  3: 12,
  4: 16,
  5: 20,
  6: 24,
  8: 32,
  10: 40,
  12: 48,
  16: 64,
} as const;
export const radius = { sm: 6, md: 10, lg: 16, xl: 24, full: 9999 } as const;
export const fontSize = {
  xs: 12,
  sm: 14,
  base: 16,
  lg: 18,
  xl: 20,
  '2xl': 24,
  '3xl': 30,
  '4xl': 36,
} as const;
export const lineHeight = { tight: 1.2, normal: 1.5 } as const;
/** Minimum touch target (px / dp). */
export const touchTarget = 48;
export const motion = { fast: 120, base: 200, slow: 320 } as const;

export const tokens = {
  color,
  truthLabel,
  space,
  radius,
  fontSize,
  lineHeight,
  touchTarget,
  motion,
};
export type Tokens = typeof tokens;

export * from './hills.ts';

/** Meaning-based colours for both themes. Web CSS variables and the mobile theme read these, and
 *  scripts/tokens.test.ts checks their contrast. `fill` is a button background, `accent` is text. */
export const semantic = {
  light: {
    surface: '#FBF8F2',
    card: '#FFFFFF',
    muted: '#F2EEE4',
    text: '#14213D',
    textMuted: '#55617A',
    fill: '#14213D',
    onFill: '#FFFFFF',
    accent: '#14213D',
    border: '#E4DED0',
    hill1: '#6C85CC',
    hill2: '#3A5BB0',
    hill3: '#14213D',
  },
  dark: {
    surface: '#0E1630',
    card: '#17234A',
    muted: '#1A2547',
    text: '#F4F6FB',
    textMuted: '#B4BFDA',
    fill: '#3A5BB0',
    onFill: '#FFFFFF',
    accent: '#B9C8F5',
    border: '#2A375F',
    hill1: '#3A5BB0',
    hill2: '#2A417F',
    hill3: '#1C2C5A',
  },
} as const;
