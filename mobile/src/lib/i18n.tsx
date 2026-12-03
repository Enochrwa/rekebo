import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';
import { messages, type Locale, type Messages } from '@rekebo/i18n';
import { deviceLocale } from './locale';

export type Values = Record<string, string | number>;

/** `translate(m, 'auth.verify.subtitle', { phone })` — dotted keys, `{name}` interpolation. */
export function translate(msgs: Messages, key: string, values?: Values): string {
  const raw = key.split('.').reduce<unknown>((node, part) => (node as Record<string, unknown> | undefined)?.[part], msgs);
  if (typeof raw !== 'string') return key; // visible in dev, never crashes a screen
  return raw.replace(/\{(\w+)\}/g, (_, name: string) => String(values?.[name] ?? `{${name}}`));
}

let currentLocale: Locale = 'rw';
/** For non-React callers (the API client's Accept-Language). */
export const getCurrentLocale = (): Locale => currentLocale;

interface I18n {
  locale: Locale;
  setLocale: (l: Locale) => void;
  t: (key: string, values?: Values) => string;
}
const Ctx = createContext<I18n | null>(null);

export function I18nProvider({ children, initial }: { children: ReactNode; initial?: Locale }) {
  const [locale, setLocaleState] = useState<Locale>(() => {
    currentLocale = initial ?? deviceLocale();
    return currentLocale;
  });
  const setLocale = useCallback((l: Locale) => {
    currentLocale = l;
    setLocaleState(l);
  }, []);
  const value = useMemo<I18n>(
    () => ({ locale, setLocale, t: (key, values) => translate(messages[locale], key, values) }),
    [locale, setLocale],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useI18n(): I18n {
  const v = useContext(Ctx);
  if (!v) throw new Error('useI18n must be used inside <I18nProvider>');
  return v;
}
