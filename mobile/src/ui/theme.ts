import { useColorScheme } from 'react-native';
import { color, semantic, touchTarget } from '@rekebo/design-tokens';

/** Unbounded, loaded in app/_layout.tsx. Used for headings only. */
export const headingFont = 'Unbounded_600SemiBold';

/** The relief: sharp corners and a hard lower edge, as if the shape stood out from the wall. */
export const relief = { borderRadius: 4, borderWidth: 1.5, borderRightWidth: 4, borderBottomWidth: 5 } as const;

/** Cards take the same corner, a size up. */


export function useTheme() {
  const dark = useColorScheme() === 'dark';
  const c = semantic[dark ? 'dark' : 'light'];
  return {
    dark,
    surface: c.surface,
    text: c.text,
    textMuted: c.textMuted,
    /** Accent for text, outlines and marks. */
    primary: c.accent,
    /** Background for primary buttons; put onPrimary on it. */
    fill: c.fill,
    onPrimary: c.onFill,
    border: c.border,
    card: c.card,
    muted: c.muted,
    pattern: [c.pattern1, c.pattern2, c.pattern3] as const,
    /** The hard edge under cards and main actions. */
    edge: dark ? color.thread[500] : c.text,
    thread: color.thread[500],
    gold: color.gold[500],
    danger: color.danger,
    success: color.success,
    /** WhatsApp actions. White text sits on it in both themes. */
    whatsapp: color.leaf[700],
    onSolid: '#FFFFFF',
    disabled: color.gray[300],
    touchTarget,
  };
}
