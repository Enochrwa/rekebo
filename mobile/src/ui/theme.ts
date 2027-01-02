import { useColorScheme } from 'react-native';
import { color, semantic, touchTarget } from '@rekebo/design-tokens';

/** Bricolage Grotesque, loaded in app/_layout.tsx. Used for headings only. */
export const headingFont = 'BricolageGrotesque_700Bold';

/** The mended corner: three soft corners and one tight one. */
export const mended = { borderTopLeftRadius: 18, borderTopRightRadius: 18, borderBottomLeftRadius: 18, borderBottomRightRadius: 4 } as const;

/** Cards take the same corner, a size up. */
export const mendedCard = { borderTopLeftRadius: 22, borderTopRightRadius: 22, borderBottomLeftRadius: 22, borderBottomRightRadius: 4 } as const;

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
    hills: [c.hill1, c.hill2, c.hill3] as const,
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
