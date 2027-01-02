/**
 * Rekebo design tokens — the single source of truth for web (Tailwind v4 theme) and mobile
 * (React Native theme). Palette values are the Imigongo identity (docs/architecture/design-system.md); the STRUCTURE is frozen: renaming a token is a breaking change.
 */
export const color = {
  // "teal" is the brand scale (now ridge black). The name is kept: renaming is a breaking change.
  teal: {
    50: '#F3F0EA',
    100: '#E7E2D8',
    200: '#CFC7B8',
    300: '#B0A693',
    400: '#7D7263',
    500: '#4B4238',
    600: '#17130F',
    700: '#241D17',
    800: '#120E0B',
    900: '#0B0907',
  },
  leaf: {
    50: '#EBF6EF',
    100: '#D0EADB',
    300: '#7FCBA0',
    500: '#238755',
    600: '#1B6E45',
    700: '#135335',
    900: '#092C1C',
  },
  gold: {
    50: '#FDF6E3',
    100: '#FAEAC0',
    300: '#F2C458',
    500: '#E0A11B',
    600: '#A8750F',
    700: '#7C560A',
  },
  /** Red ochre: ridges and focus rings. The name is kept from the earlier identity. */
  thread: { 50: '#FBEDE9', 300: '#FF9A82', 500: '#B4361F', 600: '#8F2916' },
  gray: {
    0: '#FFFFFF',
    50: '#F6F5F1',
    100: '#ECE9E2',
    200: '#D9D4C9',
    300: '#BDB6A8',
    400: '#8F877A',
    500: '#6C655A',
    600: '#575048',
    700: '#3D372F',
    800: '#26211C',
    900: '#17130F',
  },
  success: '#1F7A4A',
  warning: '#A8750F',
  danger: '#B3261E',
  info: '#1F5F8B',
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
export const radius = { sm: 2, md: 3, lg: 4, xl: 8, full: 9999 } as const;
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

export * from './imigongo.ts';

/** Meaning-based colours for both themes. Web CSS variables and the mobile theme read these, and
 *  scripts/tokens.test.ts checks their contrast. `fill` is a button background, `accent` is text. */
export const semantic = {
  light: {
    surface: '#F6F5F1',
    card: '#FFFFFF',
    muted: '#ECE9E2',
    text: '#17130F',
    textMuted: '#575048',
    fill: '#17130F',
    onFill: '#FFFFFF',
    accent: '#9C2D18',
    border: '#D9D4C9',
    pattern1: '#E0A11B',
    pattern2: '#B4361F',
    pattern3: '#17130F',
  },
  dark: {
    surface: '#120F0C',
    card: '#1D1915',
    muted: '#26211C',
    text: '#F6F3EC',
    textMuted: '#C2B9AB',
    fill: '#B4361F',
    onFill: '#FFFFFF',
    accent: '#FF9A82',
    border: '#3D362D',
    pattern1: '#E0A11B',
    pattern2: '#B4361F',
    pattern3: '#F6F3EC',
  },
} as const;
